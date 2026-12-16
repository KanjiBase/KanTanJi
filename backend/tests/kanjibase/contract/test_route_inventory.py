"""Every route the app serves is listed in contract/routes.py, and only those."""

from __future__ import annotations

import re

from fastapi.routing import APIRoute

from contract.routes import ROUTES, template_of


def served(app) -> set[str]:
    out = set()
    for route in app.routes:
        if isinstance(route, APIRoute):
            path = re.sub(r"\{(\w+):\w+\}", r"{\1}", route.path)
            out |= {f"{method} {path}" for method in route.methods}
    return out


async def test_every_route_is_listed(app):
    listed = {template_of(route) for route in ROUTES}
    assert len(listed) == len(ROUTES), "a route is listed twice"
    unlisted = sorted(served(app) - listed)
    stale = sorted(listed - served(app))
    assert not unlisted, f"Add these to contract/routes.py with who may call them: {unlisted}"
    assert not stale, f"These are listed in contract/routes.py but no longer served: {stale}"
