"""Who is asking, behind the proxy: per-address limits count the real client."""

from __future__ import annotations

import httpx
import pytest
from starlette.requests import Request

from app.core.client_address import client_address, trusted_networks

GAME = {"app": "yashiro", "name": "Yashiro", "scopes": ["practice"]}
TRUSTED = trusted_networks("127.0.0.0/8,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16")


def request(peer: str, headers: dict[str, str] | None = None) -> Request:
    raw = [(name.lower().encode(), value.encode()) for name, value in (headers or {}).items()]
    return Request({"type": "http", "client": (peer, 5000), "headers": raw})


@pytest.mark.parametrize(
    ("peer", "headers", "expected"),
    [
        ("203.0.113.5", {}, "203.0.113.5"),
        ("203.0.113.5", {"X-Forwarded-For": "198.51.100.1"}, "203.0.113.5"),
        ("203.0.113.5", {"X-Real-IP": "198.51.100.1"}, "203.0.113.5"),
        ("172.18.0.3", {"X-Forwarded-For": "198.51.100.1"}, "198.51.100.1"),
        ("172.18.0.3", {"X-Real-IP": "198.51.100.1"}, "198.51.100.1"),
        # What the client wrote itself comes first; the proxies' own entries come last.
        ("172.18.0.3", {"X-Forwarded-For": "1.2.3.4, 198.51.100.1, 10.0.0.2"}, "198.51.100.1"),
        ("172.18.0.3", {"X-Forwarded-For": "10.0.0.9, 10.0.0.2"}, "10.0.0.9"),
        ("172.18.0.3", {}, "172.18.0.3"),
        ("::1", {"X-Forwarded-For": "2001:db8::7"}, "2001:db8::7"),
        ("172.18.0.3", {"X-Forwarded-For": "not-an-address"}, "not-an-address"),
    ],
)
def test_the_client_is_the_rightmost_address_no_trusted_proxy_wrote(peer, headers, expected):
    assert client_address(request(peer, headers), TRUSTED) == expected


@pytest.mark.parametrize("value", ["10.0.0.0/8,nonsense", "300.1.1.1"])
def test_a_broken_list_of_proxies_stops_the_server(value):
    with pytest.raises(ValueError):
        trusted_networks(value)


async def test_two_clients_behind_the_proxy_are_counted_apart(api, ext):
    def ask(address: str):
        return ext.post("/connect", json=GAME, headers={"X-Forwarded-For": address})

    first = [(await ask("198.51.100.1")).status_code for _ in range(11)]
    assert first == [201] * 10 + [429]
    assert (await ask("198.51.100.2")).status_code == 201


async def test_an_untrusted_peer_cannot_pick_its_address(api, ext):
    outside = httpx.ASGITransport(app=api._transport.app, client=("203.0.113.5", 5000))
    async with httpx.AsyncClient(transport=outside, base_url="http://test/api/ext/v1") as client:
        statuses = [
            (await client.post("/connect", json=GAME, headers={"X-Forwarded-For": f"198.51.100.{n}"})).status_code
            for n in range(11)
        ]
    assert statuses == [201] * 10 + [429]
