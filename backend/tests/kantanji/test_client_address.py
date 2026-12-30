"""Who is asking, behind the proxy: per-address limits count the real client."""

from __future__ import annotations

import httpx
import pytest
from starlette.requests import Request

from app.core.client_address import TrustedProxies, _parse, address_group, client_address

GAME = {"app": "yashiro", "name": "Yashiro", "scopes": ["practice"]}
#: Loopback and the web container's nginx, by address.
TRUSTED = TrustedProxies("127.0.0.0/8,::1/128,172.30.0.10")
NGINX = "172.30.0.10"


def request(peer: str, headers: dict[str, str] | None = None) -> Request:
    raw = [(name.lower().encode(), value.encode()) for name, value in (headers or {}).items()]
    return Request({"type": "http", "client": (peer, 5000), "headers": raw})


@pytest.mark.parametrize(
    ("peer", "headers", "expected"),
    [
        ("203.0.113.5", {}, "203.0.113.5"),
        ("203.0.113.5", {"X-Forwarded-For": "198.51.100.1"}, "203.0.113.5"),
        (NGINX, {"X-Forwarded-For": "198.51.100.1"}, "198.51.100.1"),
        # What the client wrote itself comes first; the proxies' own entries come last.
        (NGINX, {"X-Forwarded-For": "1.2.3.4, 198.51.100.1, 127.0.0.1"}, "198.51.100.1"),
        (NGINX, {"X-Forwarded-For": "127.0.0.2, 127.0.0.1"}, "127.0.0.2"),
        (NGINX, {}, NGINX),
        ("::1", {"X-Forwarded-For": "2001:db8::7"}, "2001:db8::7"),
    ],
)
def test_the_client_is_the_rightmost_address_no_trusted_proxy_wrote(peer, headers, expected):
    assert client_address(request(peer, headers), TRUSTED) == expected


@pytest.mark.parametrize("peer", ["203.0.113.5", NGINX])
def test_x_real_ip_is_not_read(peer):
    """nginx sends X-Forwarded-For; a second header would be a second way in."""
    assert client_address(request(peer, {"X-Real-IP": "198.51.100.1"}), TRUSTED) == peer


@pytest.mark.parametrize(
    "forwarded",
    ["not-an-address", "198.51.100.1:443", "198.51.100.300", "[2001:db8::7]", "198.51.100.1, junk"],
)
def test_a_malformed_forwarded_entry_counts_as_the_peer(forwarded):
    assert client_address(request(NGINX, {"X-Forwarded-For": forwarded}), TRUSTED) == NGINX


@pytest.mark.parametrize(
    ("forwarded", "expected"),
    [
        ("2001:DB8:0:0::7", "2001:db8::7"),
        ("::ffff:198.51.100.1", "198.51.100.1"),
        (" 198.51.100.1 ", "198.51.100.1"),
    ],
)
def test_a_forwarded_address_is_written_one_way(forwarded, expected):
    assert client_address(request(NGINX, {"X-Forwarded-For": forwarded}), TRUSTED) == expected


@pytest.mark.parametrize(
    ("address", "group"),
    [
        ("198.51.100.1", "198.51.100.1"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:ffff:ffff:ffff:ffff", "2001:db8:1:2::/64"),
        ("unknown", "unknown"),
    ],
)
def test_ipv6_clients_are_counted_by_their_64(address, group):
    assert address_group(address) == group


@pytest.mark.parametrize("value", ["10.0.0.0/8,bad host!", "300.1.1.1", "10.0.0.0/33", "10.0.0"])
def test_a_broken_list_of_proxies_stops_the_server(value):
    with pytest.raises(ValueError):
        TrustedProxies(value)


def test_only_loopback_is_trusted_by_default():
    from app.core.config import Settings

    default = TrustedProxies(Settings.model_fields["trusted_proxies"].default)
    assert default.networks == TrustedProxies("127.0.0.0/8,::1/128").networks and default.hosts == ()


def test_a_proxy_named_by_host_is_trusted_at_the_address_it_resolves_to():
    trusted = TrustedProxies("127.0.0.1,frontend", resolve=lambda host: {"10.89.0.4"} if host == "frontend" else set())
    headers = {"X-Forwarded-For": "198.51.100.1"}
    assert client_address(request("10.89.0.4", headers), trusted) == "198.51.100.1"
    # Another container on the same network is not the proxy.
    assert client_address(request("10.89.0.5", headers), trusted) == "10.89.0.5"


def test_a_host_that_does_not_resolve_trusts_nobody():
    trusted = TrustedProxies("frontend", resolve=lambda host: set())
    assert _parse("10.89.0.4") not in trusted
    assert client_address(request("10.89.0.4", {"X-Forwarded-For": "198.51.100.1"}), trusted) == "10.89.0.4"


def test_a_host_is_looked_up_again_after_a_while(monkeypatch):
    from app.core import client_address as module

    answers = iter([{"10.89.0.4"}, {"10.89.0.9"}])
    trusted = TrustedProxies("frontend", resolve=lambda host: next(answers))
    clock = [1000.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    assert _parse("10.89.0.4") in trusted
    clock[0] += module.RESOLVE_SECONDS + 1
    assert _parse("10.89.0.9") in trusted and _parse("10.89.0.4") not in trusted


def asking_from(api, peer: str) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=api._transport.app, client=(peer, 5000))
    return httpx.AsyncClient(transport=transport, base_url="http://test/api/ext/v1")


async def test_two_clients_behind_the_proxy_are_counted_apart(api, ext):
    def ask(address: str):
        return ext.post("/connect", json=GAME, headers={"X-Forwarded-For": address})

    first = [(await ask("198.51.100.1")).status_code for _ in range(11)]
    assert first == [201] * 10 + [429]
    assert (await ask("198.51.100.2")).status_code == 201


async def test_an_untrusted_peer_cannot_pick_its_address(api, ext):
    async with asking_from(api, "203.0.113.5") as client:
        statuses = [
            (await client.post("/connect", json=GAME, headers={"X-Forwarded-For": f"198.51.100.{n}"})).status_code
            for n in range(11)
        ]
    assert statuses == [201] * 10 + [429]


@pytest.mark.parametrize("peer", ["172.17.0.1", "192.168.65.1", "10.0.0.5", "fd00::1"])
@pytest.mark.parametrize("header", ["X-Forwarded-For", "X-Real-IP"])
async def test_a_private_peer_that_is_not_the_proxy_cannot_pick_its_bucket(api, ext, peer, header):
    """Docker's gateway or a LAN address reaching :8000 directly, past nginx."""
    async with asking_from(api, peer) as client:
        statuses = [
            (await client.post("/connect", json=GAME, headers={header: f"198.51.100.{n}"})).status_code
            for n in range(11)
        ]
    assert statuses == [201] * 10 + [429]


async def test_clients_in_one_ipv6_64_share_a_bucket(api, ext):
    def ask(address: str):
        return ext.post("/connect", json=GAME, headers={"X-Forwarded-For": address})

    statuses = [(await ask(f"2001:db8:1:2::{n:x}")).status_code for n in range(1, 12)]
    assert statuses == [201] * 10 + [429]
    assert (await ask("2001:db8:1:3::1")).status_code == 201
