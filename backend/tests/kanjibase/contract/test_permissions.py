"""Who may call what: every route, sent as every kind of caller.

Access is decided on the server; a hidden button is not access control.
A caller who is let in may still get 404, 409 or 422 for this request, but
never 401 or 403; a caller who is not let in gets exactly those.
"""

from __future__ import annotations

import pytest

from contract.routes import ROLES, ROUTES, Route

DENIED = {401, 403}


def crashed(response) -> bool:
    """A server error, apart from the downloads' announced "come back later"."""
    preparing = response.status_code == 503 and "retry-after" in response.headers
    return response.status_code >= 500 and not preparing


@pytest.mark.parametrize("route", ROUTES, ids=lambda r: r.id)
async def test_access(client, people, scene, route: Route):
    # Refused callers first: an allowed call could change the state (withdraw a
    # proposal) so that a later refusal shows up as a 409 instead.
    order = sorted(ROLES, key=lambda role: role in route.allowed)
    url = route.path.format(**scene)
    wrong = []
    for role in order:
        response = await client.request(
            route.method, f"http://test{url}", headers=people[role], **route.request(scene, role)
        )
        allowed = role in route.allowed
        if allowed == (response.status_code in DENIED) or crashed(response):
            wrong.append(f"{role}: {response.status_code} {response.text[:200]}")
    assert not wrong, f"{route.id} (allowed: {sorted(route.allowed)}):\n" + "\n".join(wrong)
