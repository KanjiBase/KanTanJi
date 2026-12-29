"""Who is asking, by address, when a proxy stands between the client and us.

Behind the web container's nginx every request comes from nginx's address, so
a limit per address would put every client in one bucket. The proxy says who
it serves in ``X-Forwarded-For``, but anyone can send that header: it is
believed only from a peer in ``KANTANJI_TRUSTED_PROXIES``, and only the entries
a trusted proxy wrote. Each proxy appends the address it saw, so the client is
the rightmost entry not written about a trusted proxy; everything left of it is
whatever the client claimed. An entry that is not an address at all was not
written by a proxy of ours, so the peer is counted instead.

A proxy may be named by host name (``frontend``, the compose service): a
container's address is not fixed, and pinning one would pin the network's
subnet, which then clashes with every other project made from the same file.
Names are looked up when needed and kept for ``RESOLVE_SECONDS``; a name that
does not resolve trusts nobody.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import time
from collections.abc import Callable

from starlette.requests import Request

Network = ipaddress.IPv4Network | ipaddress.IPv6Network
Address = ipaddress.IPv4Address | ipaddress.IPv6Address

UNKNOWN = "unknown"
#: One subscriber usually gets a whole /64 and may pick any address in it.
IPV6_GROUP_PREFIX = 64


RESOLVE_SECONDS = 30.0
_HOST_NAME = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$")


def _resolve(host: str) -> set[str]:
    try:
        return {info[4][0] for info in socket.getaddrinfo(host, None)}
    except OSError:
        return set()


class TrustedProxies:
    """``KANTANJI_TRUSTED_PROXIES``: addresses, CIDR blocks or host names, comma-separated."""

    def __init__(self, value: str, resolve: Callable[[str], set[str]] = _resolve) -> None:
        networks: list[Network] = []
        hosts: list[str] = []
        for part in (part.strip() for part in value.split(",")):
            if not part:
                continue
            try:
                networks.append(ipaddress.ip_network(part, strict=False))
            except ValueError:
                # Something that looks like an address but is not one is a typo, not a host.
                if not _HOST_NAME.match(part) or part.replace(".", "").replace("/", "").isdigit():
                    raise ValueError(f"Not an address, block or host name: {part!r}") from None
                hosts.append(part.lower())
        self.networks = tuple(networks)
        self.hosts = tuple(hosts)
        self._resolve = resolve
        self._resolved: dict[str, tuple[float, frozenset[Address]]] = {}

    def __contains__(self, address: Address | None) -> bool:
        if address is None:
            return False
        if any(address in network for network in self.networks):
            return True
        return any(address in self._addresses(host) for host in self.hosts)

    def _addresses(self, host: str) -> frozenset[Address]:
        now = time.monotonic()
        cached = self._resolved.get(host)
        if cached is not None and now - cached[0] < RESOLVE_SECONDS:
            return cached[1]
        found = frozenset(a for a in (_parse(text) for text in self._resolve(host)) if a is not None)
        self._resolved[host] = (now, found)
        return found


def _parse(text: str) -> Address | None:
    try:
        address = ipaddress.ip_address(text.strip())
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def _trusted(address: Address | None, trusted: TrustedProxies) -> bool:
    return address in trusted


def client_address(request: Request, trusted: TrustedProxies) -> str:
    peer_text = request.client.host if request.client else UNKNOWN
    peer = _parse(peer_text)
    if not _trusted(peer, trusted):
        return str(peer) if peer is not None else peer_text
    forwarded = [
        entry for header in request.headers.getlist("x-forwarded-for") for entry in header.split(",")
    ]
    parsed = [_parse(entry) for entry in forwarded]
    for address in reversed(parsed):
        if address is None:
            return str(peer)
        if not _trusted(address, trusted):
            return str(address)
    if parsed:
        # Every hop is one of ours: the first is as near the client as we can see.
        return str(parsed[0])
    return str(peer)


def address_group(address: str) -> str:
    """What a per-address limit counts: the address, or an IPv6 address's /64."""
    parsed = _parse(address)
    if isinstance(parsed, ipaddress.IPv6Address):
        return str(ipaddress.IPv6Network((parsed, IPV6_GROUP_PREFIX), strict=False))
    return address
