"""Who is asking, by address, when a proxy stands between the client and us.

Behind the web container's nginx every request comes from nginx's address, so
a limit per address would put every client in one bucket. The proxy says who
it serves in ``X-Forwarded-For``, but anyone can send that header: it is
believed only from a peer in ``KANTANJI_TRUSTED_PROXIES``, and only the entries
a trusted proxy wrote. Each proxy appends the address it saw, so the client is
the rightmost entry not written about a trusted proxy; everything left of it is
whatever the client claimed. An entry that is not an address at all was not
written by a proxy of ours, so the peer is counted instead.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Sequence

from starlette.requests import Request

Network = ipaddress.IPv4Network | ipaddress.IPv6Network
Address = ipaddress.IPv4Address | ipaddress.IPv6Address

UNKNOWN = "unknown"
#: One subscriber usually gets a whole /64 and may pick any address in it.
IPV6_GROUP_PREFIX = 64


def trusted_networks(value: str) -> tuple[Network, ...]:
    """``KANTANJI_TRUSTED_PROXIES``: addresses or CIDR blocks, comma-separated."""
    return tuple(ipaddress.ip_network(part.strip(), strict=False) for part in value.split(",") if part.strip())


def _parse(text: str) -> Address | None:
    try:
        address = ipaddress.ip_address(text.strip())
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def _trusted(address: Address | None, trusted: Sequence[Network]) -> bool:
    return address is not None and any(address in network for network in trusted)


def client_address(request: Request, trusted: Sequence[Network]) -> str:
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
