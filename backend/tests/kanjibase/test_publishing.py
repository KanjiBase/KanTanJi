"""Public downloads: built ahead of time, served from permanent links."""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from conftest import kanji_doc, seed, vocab_doc

from kanjibase import cli
from kanjibase.core.config import Settings
from kanjibase.db.models import JobStatus, Publication
from kanjibase.db.session import session_scope
from kanjibase.domain.documents import EntityType, validate_document
from kanjibase.domain.slugs import collection_slugs, section_slugs, slugify
from kanjibase.domain.state import ContentState, Item
from kanjibase.external.reference import ReferenceData
from kanjibase.generators.material import Format
from kanjibase.importers.planner import plan_import
from kanjibase.importers.sheet_rows import ParsedSheets
from kanjibase.repositories import ContentRepository, PublicationRepository, SuppressionRepository, UserRepository
from kanjibase.services import publish_file, publishing
from kanjibase.services.checks import CheckService
from kanjibase.services.publishing import GENERATOR_VERSION, files_root, publish_once, published_root

URL = "http://test/data"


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

    Returns the list of ``(format, title)`` that get built, as it grows.
    """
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
    assert (await client.get(f"{URL}/japonsky-kurz/anki")).content == b"anki-1"
    assert (await client.get(f"{URL}/japonsky-kurz/anki-advanced")).content == b"anki-2"
    assert "advanced" in (await client.get(f"{URL}/japonsky-kurz/anki-advanced")).headers["content-disposition"]

    catalogue = (await client.get("/catalog")).json()
    ordering = catalogue["collections"][0]
    assert catalogue["publishing"] is False
    assert ordering["downloads"]["anki"] == "/data/japonsky-kurz/anki"
    assert "pdf" not in ordering["downloads"] and "pdf" in ordering["lessons"][0]["downloads"]
    assert ordering["lessons"][1]["downloads"]["html"] == "/data/japonsky-kurz/lekce-2/html"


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
    assert index.headers["content-security-policy"] == "sandbox allow-scripts"
    assert "content-disposition" not in index.headers
    assert "href='html/%E4%B8%80'" in index.text

    page = await client.get(f"{URL}/japonsky-kurz/lekce-1/html/一")
    assert page.status_code == 200 and "jedna" in page.text and "ruby" in page.text
    assert 'src="hanziwriter.js"' in page.text and "stroke-data" in page.text
    assert "localStorage" not in page.text, "storage throws in a sandboxed page"
    assert page.headers["content-security-policy"] == "sandbox allow-scripts"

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
    assert not old_file.exists(), "the replaced files are gone"
    async with session_scope() as session:
        assert len(await PublicationRepository(session).all()) == 1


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
    stub_slow_generators(monkeypatch)
    run_file = publishing._run_file

    def slow(job, app_settings):
        time.sleep(0.02)
        return run_file(job, app_settings)

    monkeypatch.setattr(publishing, "_run_file", slow)
    monkeypatch.setattr(publishing, "HEARTBEAT_SECONDS", 0.01)
    await course(client, reviewer_headers)
    assert await publish_once(settings)
    row = await current()
    assert row.heartbeat_at > row.started_at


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
        assert (await ui.get("/data/japonsky-kurz/anki")).content == b"anki-1"
        assert (await ui.get("/data/nope/anki")).status_code == 404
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
