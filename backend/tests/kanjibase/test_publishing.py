"""Public downloads: built ahead of time, served from permanent links."""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from conftest import DATA_DIR, kanji_doc, seed, vocab_doc

from kanjibase import cli
from kanjibase.services.publish_file import DEFAULT_PAGE_POLICY, PAGE_POLICY
from kanjibase.core.config import Settings, get_settings
from kanjibase.db.models import JobStatus, Publication
from kanjibase.db.session import session_scope
from kanjibase.domain.documents import EntityType, validate_document
from kanjibase.domain.slugs import DOWNLOAD_FORMATS, collection_slugs, section_slugs, slugify
from kanjibase.domain.state import ContentState, Item
from kanjibase.external.reference import ReferenceData
from kanjibase.generators import kanji_page, sheet
from kanjibase.generators.material import Format, build_material
from kanjibase.importers.planner import plan_import
from kanjibase.importers.sheet_rows import ParsedSheets
from kanjibase.repositories import ContentRepository, PublicationRepository, SuppressionRepository, UserRepository
from kanjibase.services import publish_file, publishing
from kanjibase.services.checks import CheckService
from kanjibase.services.publishing import GENERATOR_VERSION, files_root, publish_once, published_root

URL = "http://test/data/cs"


def lesson(key: str, name: str, kanji: list[str], order: int = 1, **extra) -> dict:
    return {"key": key, "name": name, "order": order, "kanji": kanji, **extra}


async def course(client, reviewer_headers, *more: dict) -> None:
    await seed(
        client,
        reviewer_headers,
        [
            {"op": "create", "entity_type": "kanji", "data": kanji_doc()},
            {"op": "create", "entity_type": "kanji", "data": kanji_doc("二", "dva", onyomi=["ニ"], kunyomi=["ふた"])},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc()},
            {"op": "create", "entity_type": "vocab", "data": vocab_doc("一", "一<いち>二<に>", "dvanáct")},
            {
                "op": "create",
                "entity_type": "collection",
                "data": {
                    "name": "Japonský kurz",
                    "lessons": [
                        lesson("1", "Lekce 1", ["一"], 1),
                        lesson("2", "Lekce 2", ["二"], 2),
                        lesson("x", "Skrytá", ["一"], 3, hidden=True),
                    ],
                },
            },
            *more,
        ],
    )


def stub_slow_generators(monkeypatch) -> list[tuple[str, str]]:
    """Build in this process, without Anki and PDF (they need system libraries).

    Returns the list of ``(format, title)`` that get built, as it grows. Also
    allows build requests, which the test settings refuse: no loop runs here, so
    tests call ``publish_once`` themselves.
    """
    get_settings().publish_enabled = True
    built: list[tuple[str, str]] = []
    real = publish_file.produce

    def produce(state, options, settings, out):
        if options.format in (Format.json, Format.lively):
            return real(state, options, settings, out)
        out.write_bytes(f"{options.format.value}-{options.max_significance}".encode())
        return f"{options.title}.bin", {}

    def run_file(job, settings):
        built.append((job["fmt"], job["options"]["title"]))
        try:
            publish_file.run(job, settings)
        except RuntimeError as exc:
            return str(exc)
        return None

    monkeypatch.setattr(publish_file, "produce", produce)
    monkeypatch.setattr(publishing, "_run_file", run_file)
    return built


async def current() -> Publication | None:
    async with session_scope() as session:
        return await PublicationRepository(session).current()


# -- slugs ------------------------------------------------------------------
@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Japonský školní systém", "japonsky-skolni-system"),
        ("Písmo I - Lekce 1", "pismo-i-lekce-1"),
        ("  ", ""),
        ("一二三", ""),
    ],
)
def test_slugify(name, slug):
    assert slugify(name) == slug


def test_section_slugs_stay_usable_whatever_the_name():
    lessons = [
        lesson("a", "PDF", [], 1),
        lesson("b", "一二", [], 2),
        lesson("c", "Lekce", [], 3),
        lesson("d", "Lekce", [], 4),
        lesson("e", "free", [], 5, slug="lekce"),
    ]
    assert section_slugs(lessons) == {"a": "pdf-2", "b": "section-2", "c": "lekce-2", "d": "lekce-3", "e": "lekce"}


def test_collection_slug_keeps_an_explicit_one_and_ignores_new_neighbours():
    first = {"name": "Kurz", "lessons": []}
    named = {"name": "Other", "slug": "kurz", "lessons": []}
    slugs = collection_slugs([("b", first), ("a", named)])
    assert slugs["a"].slug == "kurz" and slugs["b"].slug == "kurz-2"
    assert collection_slugs([("0", {"name": "一", "lessons": []})])["0"].slug == "ordering-1"


def test_document_rejects_a_slug_that_is_no_path_segment():
    with pytest.raises(ValueError):
        validate_document("collection", {"name": "x", "slug": "a/b"})
    assert validate_document("collection", {"name": "x"})["slug"] is None


def test_sheet_import_keeps_slugs_by_section_key():
    head = validate_document(
        "collection",
        {"name": "Kurz", "legacy_id": "1", "slug": "muj-kurz", "lessons": [lesson("1", "Lekce", ["一"], slug="moje")]},
    )
    state = ContentState([Item("c1", EntityType.collection, head)])
    sheet = {"name": "Kurz nově", "description": "", "legacy_id": "1", "published": True}
    parsed = ParsedSheets(
        collections={
            "1": {**sheet, "lessons": [lesson("1", "Přejmenovaná", ["一"], 1), lesson("2", "Nová lekce", ["二"], 2)]},
            "2": {"name": "Čistě nový", "description": "", "legacy_id": "2", "published": True, "lessons": []},
        }
    )
    changes = {c.entity_id: c.data for c in plan_import(parsed, state, language="cs").changes}
    assert changes["c1"]["slug"] == "muj-kurz"
    assert [item["slug"] for item in changes["c1"]["lessons"]] == ["moje", "nova-lekce"]
    new = next(data for key, data in changes.items() if key != "c1")
    assert new["slug"] == "ciste-novy"


async def test_slug_rules_report_clashes(client, reviewer_headers):
    await seed(
        client,
        reviewer_headers,
        [
            {"op": "create", "entity_type": "kanji", "data": kanji_doc()},
            {"op": "create", "entity_type": "collection", "data": {"name": "A", "slug": "same", "lessons": [lesson("1", "x", ["一"], slug="pdf")]}},
            {"op": "create", "entity_type": "collection", "data": {"name": "B", "slug": "same", "lessons": [lesson("1", "y", ["一"]), lesson("1", "z", ["一"], 2)]}},
        ],
    )
    async with session_scope() as session:
        content = ContentRepository(session)
        service = CheckService(content, SuppressionRepository(session), ReferenceData(), language="cs")
        _, report = await service.head()
    found = {finding.rule for finding in report.findings}
    assert {"collection.duplicate_key", "collection.duplicate_slug", "collection.section_slug"} <= found


# -- publishing -------------------------------------------------------------
async def test_every_format_gets_a_permanent_link(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    assert await publish_once(settings)
    assert await publish_once(settings) is None, "nothing changed, nothing to build"

    for format_name in ("anki", "anki-advanced", "json", "lively"):
        for path in ("japonsky-kurz", "japonsky-kurz/lekce-1"):
            response = await client.get(f"{URL}/{path}/{format_name}")
            assert response.status_code == 200, (path, format_name)
            assert "attachment" in response.headers["content-disposition"]
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-1/pdf")).status_code == 200
    assert (await client.get(f"{URL}/japonsky-kurz/pdf")).status_code == 404, "only sections have a PDF"
    for bare in ("japonsky-kurz", "no-such-ordering", "no-such-ordering/json"):
        assert (await client.get(f"{URL}/{bare}")).status_code == 404, f"{bare} names no file"
        assert (await client.head(f"{URL}/{bare}")).status_code == 404, f"{bare} names no file"
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).content == b"anki-1"
    assert (await client.get(f"{URL}/japonsky-kurz/anki-advanced")).content == b"anki-2"
    assert "advanced" in (await client.get(f"{URL}/japonsky-kurz/anki-advanced")).headers["content-disposition"]

    catalogue = (await client.get("/catalog")).json()
    ordering = catalogue["collections"][0]
    assert catalogue["publishing"] is False
    assert ordering["downloads"]["anki"] == {"url": "/data/cs/japonsky-kurz/anki", "size": 6}
    assert [item["key"] for item in catalogue["download_formats"]] == list(DOWNLOAD_FORMATS)
    assert "pdf" not in ordering["downloads"] and "pdf" in ordering["lessons"][0]["downloads"]
    assert ordering["lessons"][1]["downloads"]["html"]["url"] == "/data/cs/japonsky-kurz/lekce-2/html"


async def test_real_generators_where_they_run(client, reviewer_headers, settings):
    pytest.importorskip("anki")
    await course(client, reviewer_headers)
    assert await publish_once(settings)
    basic = await client.get(f"{URL}/japonsky-kurz/lekce-1/anki")
    advanced = await client.get(f"{URL}/japonsky-kurz/lekce-1/anki-advanced")
    assert basic.status_code == advanced.status_code == 200
    assert len(basic.content) < len(advanced.content), "the word with a later kanji is only in the advanced deck"
    deck = await client.get(f"{URL}/japonsky-kurz/json")
    assert deck.status_code == 200 and deck.json()[0]["kanji"] == "一"
    assert (await client.get(f"{URL}/japonsky-kurz/lively")).status_code == 200


async def test_kanji_pages(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)

    index = await client.get(f"{URL}/japonsky-kurz/lekce-1/html")
    assert index.status_code == 200 and "text/html" in index.headers["content-type"]
    assert index.headers["content-security-policy"] == PAGE_POLICY
    assert "content-disposition" not in index.headers
    assert "href='html/%E4%B8%80'" in index.text

    page = await client.get(f"{URL}/japonsky-kurz/lekce-1/html/一")
    assert page.status_code == 200 and "jedna" in page.text and "ruby" in page.text
    assert 'src="hanziwriter.js"' in page.text and 'src="page.js"' in page.text and "stroke-data" in page.text
    assert page.headers["content-security-policy"] == PAGE_POLICY
    assert "script-src 'self'" in PAGE_POLICY and "unsafe-inline" not in PAGE_POLICY.split(";")[1]
    script = await client.get(f"{URL}/japonsky-kurz/lekce-1/html/page.js")
    assert script.status_code == 200 and "javascript" in script.headers["content-type"]
    assert "iframeHeight" in script.text and "elf.phil.muni.cz" in script.text, "course pages size their iframes from this"

    library = await client.get(f"{URL}/japonsky-kurz/lekce-1/html/hanziwriter.js")
    assert library.status_code == 200 and "javascript" in library.headers["content-type"]
    order = (await client.get(f"{URL}/japonsky-kurz/html/order.json")).json()
    assert order["kanji"] == ["一", "二"]
    assert (await client.get(f"{URL}/japonsky-kurz/html/二")).status_code == 200
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-1/html/二")).status_code == 404, "not in this section"
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-1/html/")).status_code == 404, "its links are relative"


async def test_link_stays_while_content_follows_the_release(client, reviewer_headers, admin_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await client.post("/releases", json={"tag": "1"}, headers=admin_headers)
    await publish_once(settings)
    first = await client.get(f"{URL}/japonsky-kurz/json")
    tag = first.headers["etag"]
    old_file = published_root(settings) / (await current()).manifest["orderings"][0]["files"]["json"]["path"]
    assert (await client.get(f"{URL}/japonsky-kurz/json", headers={"If-None-Match": tag})).status_code == 304

    kanji = (await client.get("/kanji/一")).json()["kanji"]
    await seed(
        client,
        reviewer_headers,
        [{"op": "update", "entity_type": "kanji", "entity_id": kanji["id"], "data": {**kanji["data"], "onyomi": ["イツ"]}}],
    )
    assert await publish_once(settings) is None, "not released yet"
    await client.post("/releases", json={"tag": "2"}, headers=admin_headers)
    assert (await client.get("/catalog")).json()["publishing"] is True
    assert (await client.get(f"{URL}/japonsky-kurz/json")).status_code == 200, "old files until the new are ready"

    await publish_once(settings)
    second = await client.get(f"{URL}/japonsky-kurz/json", headers={"If-None-Match": tag})
    assert second.status_code == 200 and "イツ" in second.text
    assert old_file.exists(), "requests under way may still need them"
    async with session_scope() as session:
        assert len(await PublicationRepository(session).all()) == 2

    await seed(
        client,
        reviewer_headers,
        [{"op": "update", "entity_type": "kanji", "entity_id": kanji["id"], "data": {**kanji["data"], "onyomi": ["イッ"]}}],
    )
    await client.post("/releases", json={"tag": "3"}, headers=admin_headers)
    await publish_once(settings)
    assert not old_file.exists(), "one round later they are gone"
    async with session_scope() as session:
        assert len(await PublicationRepository(session).all()) == 2


async def test_requests_never_build(client, reviewer_headers, settings):
    await course(client, reviewer_headers)
    response = await client.get(f"{URL}/japonsky-kurz/anki")
    assert response.status_code == 503 and response.headers["retry-after"]
    async with session_scope() as session:
        assert not await PublicationRepository(session).all()
    catalogue = (await client.get("/catalog")).json()
    assert catalogue["publishing"] is True and catalogue["collections"][0]["downloads"] == {}


@pytest.mark.parametrize(
    "path",
    ["nope/anki", "japonsky-kurz/nope", "japonsky-kurz/nope/anki", "japonsky-kurz/html/龍", "japonsky-kurz", "japonsky-kurz/..%2f..%2fkb.sqlite", "japonsky-kurz/lekce-1/html/..%2fanki"],
)
async def test_unknown_links_are_404(client, reviewer_headers, settings, monkeypatch, path):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    assert (await client.get(f"{URL}/{path}")).status_code == 404


async def test_hidden_and_unpublished_get_nothing(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(
        client,
        reviewer_headers,
        {"op": "create", "entity_type": "collection", "data": {"name": "Tajné", "published": False, "lessons": [lesson("1", "L", ["一"])]}},
    )
    await publish_once(settings)
    assert (await client.get(f"{URL}/japonsky-kurz/skryta/anki")).status_code == 404
    assert (await client.get(f"{URL}/tajne/anki")).status_code == 404
    assert (await client.get(f"{URL}/japonsky-kurz/html/order.json")).json()["kanji"] == ["一", "二"]


async def test_lost_files_are_built_again(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    built = await publish_once(settings)
    shutil.rmtree(files_root(settings))
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).status_code == 503
    assert await publish_once(settings) == built
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).status_code == 200


async def test_dead_build_is_taken_over_and_live_one_left_alone(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    async with session_scope() as session:
        head = (await client.get("/stats")).json()["head_revision"]
        session.add(Publication(id="dead", revision_id=head, generator_version=GENERATOR_VERSION, status=JobStatus.running))
    assert await publish_once(settings) is None, "someone is at it"

    async with session_scope() as session:
        row = await PublicationRepository(session).get("dead")
        row.heartbeat_at = datetime.now(timezone.utc) - timedelta(minutes=settings.publish_stale_minutes + 1)
    assert await publish_once(settings) == "dead"
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).status_code == 200


async def test_one_failing_set_costs_only_its_own_link(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    real = publish_file.produce

    def flaky(state, options, app_settings, out):
        if options.format.value == "pdf" and "Lekce 1" in (options.title or ""):
            raise RuntimeError("boom")
        return real(state, options, app_settings, out)

    monkeypatch.setattr(publish_file, "produce", flaky)
    await course(client, reviewer_headers)
    assert await publish_once(settings)
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-1/pdf")).status_code == 404
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-2/pdf")).status_code == 200
    assert "boom" in (await current()).manifest["errors"][0]


async def test_total_failure_keeps_serving_the_previous_files(client, reviewer_headers, admin_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await client.post("/releases", json={"tag": "1"}, headers=admin_headers)
    good = await publish_once(settings)

    monkeypatch.setattr(publishing, "_run_file", lambda job, app_settings: "boom")
    # Something new in every set, so nothing can be reused.
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "vocab", "data": vocab_doc("一", "一<ひと>", "x")}])
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "vocab", "data": vocab_doc("二", "二<ふた>", "y")}])
    await client.post("/releases", json={"tag": "2"}, headers=admin_headers)
    assert await publish_once(settings) is None
    assert (await current()).id == good
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).status_code == 200
    assert await publish_once(settings) is None, "not retried straight away"


async def test_backfill_keeps_every_link(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    before = (await client.get("/catalog")).json()["collections"][0]

    async with session_scope() as session:
        assert await UserRepository(session).by_username("reviewer")
    await cli._backfill_slugs(SimpleNamespace(merge_as="reviewer"))
    await publish_once(settings)
    assert (await client.get("/catalog")).json()["collections"][0]["downloads"] == before["downloads"]

    # Stored now, so a rename no longer moves the link.
    entity = (await client.get("/entities", params={"type": "collection"})).json()["items"][0]
    assert entity["data"]["slug"] == "japonsky-kurz"
    await seed(
        client,
        reviewer_headers,
        [{"op": "update", "entity_type": "collection", "entity_id": entity["id"], "data": {**entity["data"], "name": "Přejmenováno"}}],
    )
    await publish_once(settings)
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).status_code == 200


# -- reuse ------------------------------------------------------------------
async def test_a_change_rebuilds_only_the_sets_it_touches(client, reviewer_headers, settings, monkeypatch):
    built = stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    assert len(built) == 5 + 6 + 6, "whole ordering without its PDF, then two sections"
    untouched = await client.get(f"{URL}/japonsky-kurz/lekce-1/anki")
    built.clear()

    kanji = (await client.get("/kanji/二")).json()["kanji"]
    await seed(
        client,
        reviewer_headers,
        [{"op": "update", "entity_type": "kanji", "entity_id": kanji["id"], "data": {**kanji["data"], "meaning": {"cs": "DVA"}}}],
    )
    assert await publish_once(settings)
    assert {title for _, title in built} == {"Japonský kurz", "Japonský kurz – Lekce 2"}

    same = await client.get(f"{URL}/japonsky-kurz/lekce-1/anki", headers={"If-None-Match": untouched.headers["etag"]})
    assert same.status_code == 304, "an unchanged file keeps its ETag"
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-2/anki")).status_code == 200


async def test_a_new_link_name_builds_nothing(client, reviewer_headers, settings, monkeypatch):
    built = stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    built.clear()

    entity = (await client.get("/entities", params={"type": "collection"})).json()["items"][0]
    await seed(
        client,
        reviewer_headers,
        [{"op": "update", "entity_type": "collection", "entity_id": entity["id"], "data": {**entity["data"], "slug": "kurz"}}],
    )
    assert await publish_once(settings)
    assert built == []
    assert (await client.get(f"{URL}/kurz/anki")).status_code == 200
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).status_code == 404


async def test_interrupted_build_continues_where_it_stopped(client, reviewer_headers, settings, monkeypatch):
    class Killed(BaseException):
        """Like the pod going away: nothing gets to clean up."""

    built = stub_slow_generators(monkeypatch)
    run_file = publishing._run_file

    def dies_on_the_fourth(job, app_settings):
        if len(built) == 3:
            raise Killed
        return run_file(job, app_settings)

    monkeypatch.setattr(publishing, "_run_file", dies_on_the_fourth)
    await course(client, reviewer_headers)
    with pytest.raises(Killed):
        await publish_once(settings)
    assert await publish_once(settings) is None, "it looks alive until its heartbeat runs out"

    async with session_scope() as session:
        row = (await PublicationRepository(session).all())[0]
        row.heartbeat_at = datetime.now(timezone.utc) - timedelta(minutes=settings.publish_stale_minutes + 1)
    monkeypatch.setattr(publishing, "_run_file", run_file)
    built.clear()
    assert await publish_once(settings)
    assert len(built) == 17 - 3, "the three finished files are not built again"
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-2/anki")).status_code == 200


async def test_leftovers_of_dead_builds_are_removed(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    head = (await client.get("/stats")).json()["head_revision"]
    long_ago = datetime.now(timezone.utc) - timedelta(minutes=settings.publish_stale_minutes + 1)
    async with session_scope() as session:
        session.add(Publication(id="dead", revision_id=head, generator_version=1, status=JobStatus.running, heartbeat_at=long_ago))
        session.add(Publication(id="live", revision_id=head, generator_version=0, status=JobStatus.running))
    leftovers = [published_root(settings) / "old-build.tmp", files_root(settings) / "unused", files_root(settings) / "half.tmp"]
    for path in leftovers:
        path.mkdir(parents=True)
    (published_root(settings) / "dead.state.json").write_text("[]")
    (published_root(settings) / "live.state.json").write_text("[]")

    assert await publish_once(settings)
    assert not any(path.exists() for path in leftovers)
    assert not (published_root(settings) / "dead.state.json").exists()
    assert (published_root(settings) / "live.state.json").exists(), "another process may still be using it"
    async with session_scope() as session:
        ids = {p.id for p in await PublicationRepository(session).all()}
    assert "dead" not in ids and "live" in ids


async def test_heartbeat_runs_during_a_long_file(client, reviewer_headers, settings, monkeypatch):
    monkeypatch.setattr(publishing, "HEARTBEAT_SECONDS", 0.01)
    await course(client, reviewer_headers)
    head = (await client.get("/stats")).json()["head_revision"]
    async with session_scope() as session:
        row = Publication(revision_id=head, generator_version=GENERATOR_VERSION, status=JobStatus.running)
        session.add(row)
        await session.flush()
        row_id, before = row.id, row.heartbeat_at
    async with publishing._beating(row_id):
        await asyncio.sleep(0.1)
    async with session_scope() as session:
        assert (await PublicationRepository(session).get(row_id)).heartbeat_at.replace(tzinfo=None) > before.replace(tzinfo=None)


async def test_lost_progress_update_does_not_stop_the_build(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)

    def no_database():
        raise OSError("database went away")

    await course(client, reviewer_headers)
    claim = await publishing._claim(settings)
    monkeypatch.setattr(publishing, "session_scope", no_database)
    await publishing._save_progress(claim[0], {"total": 1})


# -- the process of its own -------------------------------------------------
async def _job(client, reviewer_headers, settings, tmp_path, fmt: str = "json") -> dict:
    await course(client, reviewer_headers)
    async with session_scope() as session:
        state = await ContentRepository(session).load_state()
    publish_file.write_snapshot(state, tmp_path / "state.json")
    collection = state.collections[0]
    selection = publishing.Selection(collection_id=collection.id, lesson_keys=["1"])
    options = publish_file.options_for(fmt, selection, "Test", "cs")
    return {
        "snapshot": str(tmp_path / "state.json"),
        "out": str(tmp_path / "out"),
        "fmt": fmt,
        "options": options.model_dump(mode="json"),
        "memory_mb": settings.publish_file_memory_mb,
    }


async def test_child_process_builds_a_file(client, reviewer_headers, settings, tmp_path):
    job = await _job(client, reviewer_headers, settings, tmp_path)
    assert publishing._run_file(job, settings) is None
    assert (tmp_path / "out" / "json.json").exists() and (tmp_path / "out" / publish_file.RESULT).exists()


async def test_child_failure_is_reported(client, reviewer_headers, settings, tmp_path, monkeypatch):
    code = "import sys; sys.stderr.write('kaput'); sys.exit(3)"
    monkeypatch.setattr(publishing, "_command", lambda: [sys.executable, "-c", code])
    job = await _job(client, reviewer_headers, settings, tmp_path)
    assert publishing._run_file(job, settings) == "exit code 3: kaput"


async def test_child_is_stopped_at_the_time_limit(client, reviewer_headers, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(publishing, "_command", lambda: [sys.executable, "-c", "import time; time.sleep(30)"])
    job = await _job(client, reviewer_headers, settings, tmp_path)
    limited = settings.model_copy(update={"publish_file_timeout_seconds": 1})
    started = time.monotonic()
    assert "timed out" in publishing._run_file(job, limited)
    assert time.monotonic() - started < 15


def test_child_memory_limit():
    pytest.importorskip("resource")
    code = "from kanjibase.services.publish_file import _restrain; _restrain(600); bytearray(1500 * 1024 * 1024)"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, encoding="utf-8")
    assert done.returncode != 0 and "MemoryError" in done.stderr


def test_snapshot_round_trip(tmp_path):
    state = ContentState([Item("k1", EntityType.kanji, kanji_doc())])
    publish_file.write_snapshot(state, tmp_path / "state.json")
    assert publish_file.read_snapshot(tmp_path / "state.json").kanji_by_char["一"].data == state.kanji_by_char["一"].data


# -- on request -------------------------------------------------------------
async def test_only_reviewers_can_request_a_build(client, reviewer_headers, contributor_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    assert (await client.post("/publishing/build", json={})).status_code in (401, 403)
    assert (await client.post("/publishing/build", json={}, headers=contributor_headers)).status_code == 403
    assert (await client.post("/publishing/build", json={}, headers=reviewer_headers)).status_code == 202


async def test_requested_build_reuses_unchanged_files_and_retries_failed(client, reviewer_headers, settings, monkeypatch):
    built = stub_slow_generators(monkeypatch)
    real = publish_file.produce
    fail = {"on": True}

    def flaky(state, options, app_settings, out):
        if fail["on"] and options.format.value == "pdf":
            raise RuntimeError("boom")
        return real(state, options, app_settings, out)

    monkeypatch.setattr(publish_file, "produce", flaky)
    await course(client, reviewer_headers)
    await publish_once(settings)
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-1/pdf")).status_code == 404
    built.clear()
    fail["on"] = False

    request = await client.post("/publishing/build", json={}, headers=reviewer_headers)
    assert request.json()["build"]["status"] == "queued"
    assert await publish_once(settings)
    assert sorted(fmt for fmt, _ in built) == ["pdf", "pdf"], "everything else was unchanged"
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-1/pdf")).status_code == 200


async def test_rebuild_everything_keeps_links_until_it_is_done(client, reviewer_headers, settings, monkeypatch):
    built = stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    built.clear()
    old = (await client.get(f"{URL}/japonsky-kurz/anki")).headers["etag"]
    run_file = publishing._run_file
    served = []

    def checks_links(job, app_settings):
        served.append((published_root(settings) / manifest_path).exists())
        return run_file(job, app_settings)

    manifest_path = (await current()).manifest["orderings"][0]["files"]["anki"]["path"]
    monkeypatch.setattr(publishing, "_run_file", checks_links)
    assert (await client.post("/publishing/build", json={"force": True}, headers=reviewer_headers)).status_code == 202
    assert await publish_once(settings)
    assert len(built) == 17 and all(served), "every file rebuilt while the old ones stayed in place"
    response = await client.get(f"{URL}/japonsky-kurz/anki", headers={"If-None-Match": old})
    assert response.status_code == 200, "the file is a new one"
    async with session_scope() as session:
        assert len(await PublicationRepository(session).all()) == 2, "the new one and the one it replaced"


async def test_second_request_is_refused_while_one_waits_or_runs(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    assert (await client.post("/publishing/build", json={}, headers=reviewer_headers)).status_code == 202
    assert (await client.post("/publishing/build", json={}, headers=reviewer_headers)).status_code == 409
    await publish_once(settings)
    assert (await client.post("/publishing/build", json={}, headers=reviewer_headers)).status_code == 202


async def test_dead_build_does_not_block_a_request(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    head = (await client.get("/stats")).json()["head_revision"]
    long_ago = datetime.now(timezone.utc) - timedelta(minutes=settings.publish_stale_minutes + 1)
    async with session_scope() as session:
        session.add(Publication(revision_id=head, generator_version=GENERATOR_VERSION, status=JobStatus.running, heartbeat_at=long_ago))
    assert (await client.post("/publishing/build", json={}, headers=reviewer_headers)).status_code == 202


async def test_request_is_refused_when_publishing_is_off(client, reviewer_headers, settings):
    assert not settings.publish_enabled
    await course(client, reviewer_headers)
    # conftest switches the loop off; the endpoint must not queue what nothing will run.
    response = await client.post("/publishing/build", json={}, headers=reviewer_headers)
    assert response.status_code == 409 and "switched off" in response.json()["detail"]


async def test_progress_reports_each_file(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    run_file = publishing._run_file
    seen = []

    def spy(job, app_settings):
        seen.append(job["fmt"])
        return "boom" if job["fmt"] == "lively" else run_file(job, app_settings)

    monkeypatch.setattr(publishing, "_run_file", spy)
    await course(client, reviewer_headers)
    await publish_once(settings)
    status = (await client.get("/publishing")).json()
    assert status["build"] is None and status["revision_id"] == status["current"]["revision_id"]
    progress = status["current"]["progress"]
    assert progress["total"] == progress["done"] == 17 and progress["current"] is None
    states = Counter(item["state"] for item in progress["items"])
    assert states == {"built": 14, "failed": 3} and progress["failed"] == 3
    whole = next(item for item in progress["items"] if item["format"] == "anki")
    assert whole["section"] is None and whole["ordering"] == "Japonský kurz" and whole["seconds"] is not None


async def test_progress_is_visible_during_a_build(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    snapshots = []
    real = publishing._save_progress

    async def spy(publication_id, progress):
        await real(publication_id, progress)
        snapshots.append((await client.get("/publishing")).json()["build"])

    monkeypatch.setattr(publishing, "_save_progress", spy)
    await course(client, reviewer_headers)
    await publish_once(settings)
    first = snapshots[0]
    assert first["status"] == "running" and first["progress"]["done"] == 0
    assert "Japonský kurz" in first["progress"]["current"]
    assert first["progress"]["items"][0]["state"] == "building" and first["progress"]["items"][1]["state"] == "waiting"


async def test_error_messages_are_for_reviewers(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    run_file = publishing._run_file
    monkeypatch.setattr(publishing, "_run_file", lambda job, s: "boom" if job["fmt"] == "pdf" else run_file(job, s))
    await course(client, reviewer_headers)
    await publish_once(settings)
    public = (await client.get("/publishing")).json()["current"]
    assert public["error_count"] == 2 and "errors" not in public
    private = (await client.get("/publishing", headers=reviewer_headers)).json()["current"]
    assert "boom" in private["errors"][0]


async def test_crash_during_a_requested_rebuild_leaves_links_alone(client, reviewer_headers, settings, monkeypatch):
    class Killed(BaseException):
        pass

    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)

    def dies(job, app_settings):
        raise Killed

    run_file = publishing._run_file
    monkeypatch.setattr(publishing, "_run_file", dies)
    await client.post("/publishing/build", json={"force": True}, headers=reviewer_headers)
    with pytest.raises(Killed):
        await publish_once(settings)
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).status_code == 200

    async with session_scope() as session:
        row = await PublicationRepository(session).active()
        row.heartbeat_at = datetime.now(timezone.utc) - timedelta(minutes=settings.publish_stale_minutes + 1)
    monkeypatch.setattr(publishing, "_run_file", run_file)
    assert await publish_once(settings)
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).status_code == 200
    assert (await client.get("/publishing")).json()["build"] is None


# -- no broken links during updates -----------------------------------------
async def _change_every_set(client, reviewer_headers) -> None:
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "vocab", "data": vocab_doc("一", "一<ひと>", "x")}])
    await seed(client, reviewer_headers, [{"op": "create", "entity_type": "vocab", "data": vocab_doc("二", "二<ふた>", "y")}])


def fail_format(monkeypatch, fmt: str) -> None:
    run_file = publishing._run_file
    monkeypatch.setattr(publishing, "_run_file", lambda job, s: "boom" if job["fmt"] == fmt else run_file(job, s))


async def test_failed_file_keeps_serving_its_previous_version(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    before = (await client.get(f"{URL}/japonsky-kurz/lekce-1/anki")).content
    good_run_file = publishing._run_file

    fail_format(monkeypatch, "anki")
    await _change_every_set(client, reviewer_headers)
    assert await publish_once(settings)
    response = await client.get(f"{URL}/japonsky-kurz/lekce-1/anki")
    assert response.status_code == 200 and response.content == before
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).status_code == 200
    status = (await client.get("/publishing", headers=reviewer_headers)).json()["current"]
    assert status["stale_count"] == 3 and status["error_count"] == 3 and "boom" in status["errors"][0]
    assert Counter(item["state"] for item in status["progress"]["items"])["kept"] == 3

    # Retried when the time comes, not before, and then it is current again.
    monkeypatch.setattr(publishing, "_run_file", good_run_file)
    assert await publish_once(settings) is None
    async with session_scope() as session:
        row = await PublicationRepository(session).current()
        row.finished_at = datetime.now(timezone.utc) - timedelta(minutes=settings.publish_retry_minutes + 1)
    assert await publish_once(settings)
    status = (await client.get("/publishing", headers=reviewer_headers)).json()["current"]
    assert status["stale_count"] == 0 and status["error_count"] == 0


async def test_failed_pages_keep_all_their_parts(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    fail_format(monkeypatch, "html")
    await _change_every_set(client, reviewer_headers)
    assert await publish_once(settings)
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-1/html")).status_code == 200
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-1/html/一")).status_code == 200
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-1/html/page.js")).status_code == 200


async def test_failed_file_without_previous_version_has_no_link(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    fail_format(monkeypatch, "pdf")
    await course(client, reviewer_headers)
    await publish_once(settings)
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-1/pdf")).status_code == 404


async def test_removed_content_does_go_away(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    entity = (await client.get("/entities", params={"type": "collection"})).json()["items"][0]
    lessons = [item for item in entity["data"]["lessons"] if item["key"] != "2"]
    await seed(
        client,
        reviewer_headers,
        [{"op": "update", "entity_type": "collection", "entity_id": entity["id"], "data": {**entity["data"], "lessons": lessons}}],
    )
    assert await publish_once(settings)
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-2/anki")).status_code == 404
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-1/anki")).status_code == 200


async def test_lost_file_is_served_from_the_previous_publication(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    await _change_every_set(client, reviewer_headers)
    await publish_once(settings)
    path = (await current()).manifest["orderings"][0]["files"]["anki"]["path"]
    shutil.rmtree(published_root(settings) / path.rsplit("/", 1)[0])
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).status_code == 200

    shutil.rmtree(files_root(settings))
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).status_code == 503


async def test_link_never_fails_during_a_build_and_swap(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    await _change_every_set(client, reviewer_headers)
    statuses = []
    real = publishing._save_progress

    async def polls(publication_id, progress):
        await real(publication_id, progress)
        for path in ("japonsky-kurz/anki", "japonsky-kurz/lekce-1/pdf", "japonsky-kurz/lekce-1/html/一", "japonsky-kurz/lekce-1/html/page.js"):
            statuses.append((await client.get(f"{URL}/{path}")).status_code)

    monkeypatch.setattr(publishing, "_save_progress", polls)
    assert await publish_once(settings)
    assert len(statuses) > 60 and set(statuses) == {200}


async def test_page_keeps_the_policy_it_was_built_for(client, reviewer_headers, settings, monkeypatch):
    built = stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    url = f"{URL}/japonsky-kurz/lekce-1/html/一"
    assert (await client.get(url)).headers["content-security-policy"] == PAGE_POLICY

    # New code with a stricter policy: published pages keep theirs until replaced.
    stricter = PAGE_POLICY + "; object-src 'none'"
    monkeypatch.setattr(publish_file, "PAGE_POLICY", stricter)
    assert (await client.get(url)).headers["content-security-policy"] == PAGE_POLICY

    monkeypatch.setattr(publishing, "PAGE_POLICY", stricter)
    built.clear()
    assert (await client.post("/publishing/build", json={}, headers=reviewer_headers)).status_code == 202
    assert await publish_once(settings)
    assert {fmt for fmt, _ in built} == {"html"}, "only pages depend on it"
    assert (await client.get(url)).headers["content-security-policy"] == stricter
    assert (await client.get(f"{URL}/japonsky-kurz/lekce-1/html")).headers["content-security-policy"] == stricter


async def test_page_published_without_a_policy_gets_the_frozen_one(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    async with session_scope() as session:
        row = await PublicationRepository(session).current()
        manifest = json.loads(json.dumps(row.manifest))
        for node in [manifest["orderings"][0], *manifest["orderings"][0]["sections"]]:
            node.pop("page_policy", None)
            node["files"].get("html", {}).pop("policy", None)
        row.manifest = manifest
    response = await client.get(f"{URL}/japonsky-kurz/lekce-1/html/一")
    assert response.headers["content-security-policy"] == DEFAULT_PAGE_POLICY


def test_frozen_policy_is_not_edited():
    """Pages published before files stored their policy depend on this exact text.
    If it fails, change PAGE_POLICY instead."""
    assert DEFAULT_PAGE_POLICY == (
        "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; "
        "img-src 'self' data:; base-uri 'none'; form-action 'none'"
    )


def test_unchanged_policy_leaves_fingerprints_alone():
    """So deploying this rebuilt nothing."""
    material, _ = page_material()
    assert publishing.fingerprint("html", material) == publishing.fingerprint("html", material, "")


# -- kanji pages ------------------------------------------------------------
def page_material(**kanji_extra) -> tuple:
    doc = validate_document("kanji", kanji_doc("土", "zem", notes=[{"label": "備<び>考<こう>", "text": "Pozn. 土<ど>"}], **kanji_extra))
    required = {**vocab_doc("土", "土<つち>", "půda"), "labels": ["fukisokuna"], "examples": [{"text": "土<つち>です", "translation": "je to půda"}]}
    later = {**vocab_doc("土", "土<と>地<ち>", "pozemek"), "notes": [{"label": "L", "text": "slovní pozn."}]}
    collection = {"name": "K", "lessons": [lesson("1", "L", ["土"])]}
    items = [
        Item("k", EntityType.kanji, doc),
        Item("v1", EntityType.vocab, validate_document("vocab", required)),
        Item("v2", EntityType.vocab, validate_document("vocab", later)),
        Item("c", EntityType.collection, validate_document("collection", collection)),
    ]
    state = ContentState(items)
    selection = publishing.Selection(collection_id="c", lesson_keys=["1"])
    return build_material(state, publish_file.options_for("html", selection, "K", "cs")), state


def rendered_page(reference) -> str:
    material, _ = page_material()
    return kanji_page.render_page(material.kanji[0], material, DATA_DIR, reference).decode("utf-8")


def test_page_has_everything_the_old_pages_had(reference):
    page = rendered_page(reference)
    for setting in ("showFurigana", "showSentences", "showVocabProperties"):
        assert f'data-setting="{setting}"' in page
    assert 'id="toggleControls"' in page and 'id="controls" hidden' in page, "settings start folded away"
    assert "Onyomi" in page and "Kunyomi" in page and "Význam" in page
    assert "Radikál" in page and "土" in page.split("Radikál")[1], "the kangxi radical of 土 is 土"
    assert "Povinná slovíčka" in page and "Budou v sadě / Rozšiřující" in page
    assert page.index("Povinná") < page.index("půda") < page.index("Budou") < page.index("pozemek")
    assert 'class="word"' in page and 'data-copied="Zkopírováno"' in page
    assert 'class="fold"' in page and "je to půda" in page
    assert "nepravidelné čtení" in page and "Čtení nelze odvodit" in page, "property pill and its explanation"
    assert "#E65563" in page
    assert 'class="notes"' in page and "<ruby>備<rt>び</rt></ruby>" in page, "note title reads as furigana, not as markup"
    assert "slovní pozn." in page


def test_page_runs_no_inline_script(reference):
    page = rendered_page(reference)
    inline = [m for m in re.findall(r"<script([^>]*)>(.*?)</script>", page, re.S) if "src=" not in m[0]]
    assert all('type="application/json"' in attributes for attributes, _ in inline), "the policy would block these"
    assert not re.search(r"<[^>]+\son[a-z]+\s*=", page), "and these"


def test_page_escapes_contributed_text(reference):
    material, _ = page_material()
    material.kanji[0].words[0].item.data["meaning"]["cs"] = "<img src=x onerror=alert(1)>"
    page = kanji_page.render_page(material.kanji[0], material, DATA_DIR, reference).decode("utf-8")
    assert "<img" not in page and "&lt;img" in page


def test_page_without_stroke_data_shows_the_character(reference, tmp_path):
    material, _ = page_material()
    page = kanji_page.render_page(material.kanji[0], material, tmp_path, reference).decode("utf-8")
    assert "stroke-data" not in page and 'class="stroke-target">土<' in page and "hanziwriter.js" not in page


def test_latin_fonts_come_before_japanese_ones():
    stack = sheet.CSS.split("--text-font:")[1].split(";")[0]
    assert stack.index("system-ui") < stack.index("Noto Sans JP"), "Japanese fonts misplace Czech accents"


def test_sheet_note_label_reads_as_furigana():
    material, _ = page_material()
    assert "<ruby>備<rt>び</rt></ruby>" in sheet.render_html(material)
    assert "備&lt;" not in sheet.render_html(material)


# -- serving ----------------------------------------------------------------
async def test_links_win_over_the_web_ui(tmp_path, settings, client, reviewer_headers, monkeypatch):
    """The UI's catch-all would answer these with index.html; tests have no UI otherwise."""
    import httpx

    from kanjibase.main import create_app

    stub_slow_generators(monkeypatch)
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>spa</html>")
    app = create_app(settings.model_copy(update={"web_dist_dir": dist}))
    await course(client, reviewer_headers)
    await publish_once(settings)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as ui:
        assert (await ui.get("/data/cs/japonsky-kurz/anki")).content == b"anki-1"
        assert (await ui.get("/data/cs/nope/anki")).status_code == 404
        assert "spa" in (await ui.get("/catalog")).text


async def test_head_needs_no_body(client, reviewer_headers, settings, monkeypatch):
    stub_slow_generators(monkeypatch)
    await course(client, reviewer_headers)
    await publish_once(settings)
    response = await client.head(f"{URL}/japonsky-kurz/anki")
    assert response.status_code == 200 and response.content == b"" and response.headers["etag"]


def test_downloads_path_must_be_free(monkeypatch):
    for bad in ("api", "assets", "kanji", "a/b", ""):
        with pytest.raises(ValueError):
            Settings(downloads_path=bad)
    assert Settings(downloads_path="files").downloads_path == "files"


def test_public_root_is_part_of_the_links():
    assert Settings(public_root="/db").downloads_root == "/db/data"
