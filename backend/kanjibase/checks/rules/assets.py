"""Attached files: licensing and broken links."""

from __future__ import annotations

from kanjibase.checks.engine import CheckContext, Fix, Rule, Severity, rule
from kanjibase.domain.documents import REDISTRIBUTABLE, EntityType, License


@rule(
    "asset.license_unknown",
    title="Licence not cleared",
    description="Assets with an unknown or restricted licence stay out of published and generated material "
    "until someone records where they come from.",
    severity=Severity.info,
    category="Assets",
)
def license_unknown(r: Rule, ctx: CheckContext):
    for item in ctx.state.assets:
        licence = License(item.data.get("license", "unknown"))
        if licence not in REDISTRIBUTABLE:
            yield ctx.finding(
                r, EntityType.asset, item.id, f"Licence is '{licence.value}' — not used in exports.", field="license"
            )


@rule(
    "asset.broken_link",
    title="Asset attached to a missing entry",
    description="The kanji or word this asset was attached to no longer exists.",
    severity=Severity.warning,
    category="Assets",
)
def broken_link(r: Rule, ctx: CheckContext):
    for item in ctx.state.assets:
        links = item.data.get("links", [])
        fixed = {**item.data, "links": [link for link in links if link["entity_id"] in ctx.state]}
        for link in links:
            if link["entity_id"] not in ctx.state:
                yield ctx.finding(
                    r,
                    EntityType.asset,
                    item.id,
                    f"Linked {link['entity_type']} {link['entity_id']} does not exist.",
                    field="links",
                    fix=Fix("Remove dead links", EntityType.asset, item.id, fixed),
                )
