"""Who is asking, by address, when a proxy stands between the client and us.

Behind the web container's nginx every request comes from nginx's address, so
a limit per address would put every client in one bucket. The proxy says who
it serves in ``X-Forwarded-For`` (or ``X-Real-IP``), but anyone can send those
headers: they are believed only from a peer in ``KANTANJI_TRUSTED_PROXIES``,
and only the entries a trusted proxy wrote. Each proxy appends the address it
saw, so the client is the rightmost entry not written about a trusted proxy;
everything left of it is whatever the client claimed.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Sequence

from starlette.requests import Request

Network = ipaddress.IPv4Network | ipaddress.IPv6Network

UNKNOWN = "unknown"


def trusted_networks(value: str) -> tuple[Network, ...]:
    """``KANTANJI_TRUSTED_PROXIES``: addresses or CIDR blocks, comma-separated."""
    return tuple(ipaddress.ip_network(part.strip(), strict=False) for part in value.split(",") if part.strip())


def _trusted(address: str, trusted: Sequence[Network]) -> bool:
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(parsed in network for network in trusted)


def client_address(request: Request, trusted: Sequence[Network]) -> str:
    peer = request.client.host if request.client else UNKNOWN
    if not _trusted(peer, trusted):
        return peer
    forwarded = [
        entry.strip()
        for header in request.headers.getlist("x-forwarded-for")
        for entry in header.split(",")
        if entry.strip()
    ]
    for entry in reversed(forwarded):
        if not _trusted(entry, trusted):
            return entry
    if forwarded:
        # Every hop is one of ours: the first is as near the client as we can see.
        return forwarded[0]
    return request.headers.get("x-real-ip", "").strip() or peer
