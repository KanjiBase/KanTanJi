from kanjibase.domain.documents import EntityType
from kanjibase.domain.state import ContentState, Item
from kanjibase.importers.backfill import plan_backfill
from kanjibase.importers.sheet_rows import parse_sheets

SHEET = {
    "s": [
        ["kanji", "百", "imi", "sto", "onyomi", "ヒャク", "onyomi-", "ビャク、ピャク", "kunyomi", "もも"],
        ["kanji", "刀", "imi", "meč", "onyomi", "トウ", "kunyomi", "かたな", "Podobný se 力."],
        ["kanji", "刀", "tango", "刀<かたな>", "imi", "meč", "備考", "první", "備考", "druhá<br>řádka"],
        ["kanji", "刀", "tango", "竹<しな>刀<い>", "imi", "bambusový meč", "tsukaikata", "x。y", "tsukaikata"],
    ]
}


def _state(*items: Item) -> ContentState:
    return ContentState(items)


def _changes(plan):
    return {(c.op.value, c.data.get("char") or c.data.get("tango")): c.data for c in plan.changes}


def test_backfill_only_adds():
    state = _state(
        # imported by the old parser: plain readings, edited in the app since
        Item("k1", EntityType.kanji, {"char": "百", "meaning": {"cs": "sto (číslo)"}, "onyomi": ["ヒャク", "ビャク"], "kunyomi": []}),
        # created as a stub from its words, the kanji row itself was skipped
        Item("k2", EntityType.kanji, {"char": "刀", "meaning": {}, "onyomi": [], "kunyomi": [], "notes": []}),
        Item("w1", EntityType.vocab, {"kanji": "刀", "tango": "刀<かたな>", "meaning": {"cs": "meč"}, "notes": [
            {"label": "備考", "text": "první"},
        ]}),
    )
    plan = plan_backfill(parse_sheets(SHEET), state, language="cs")
    changes = _changes(plan)

    hundred = changes[("update", "百")]
    assert hundred["meaning"] == {"cs": "sto (číslo)"}  # edited meaning stays
    assert hundred["onyomi"] == [{"text": "ヒャク", "significance": 0}, {"text": "ビャク", "significance": 1}]
    assert hundred["kunyomi"] == [{"text": "もも", "significance": 0}]  # was empty
    assert any("ピャク" in k for k in plan.kept)  # removed in the app, not re-added

    sword = changes[("update", "刀")]
    assert sword["meaning"] == {"cs": "meč"}
    assert [r["text"] for r in sword["onyomi"]] == ["トウ"]
    assert [n["text"] for n in sword["notes"]] == ["Podobný se 力."]

    word = changes[("update", "刀<かたな>")]
    assert [n["text"] for n in word["notes"]] == ["první", "druhá\nřádka"]

    created = changes[("create", "竹<しな>刀<い>")]
    assert created["examples"] == [{"text": "x。", "translation": "y"}]
    assert plan.added["words created"] == ["刀 竹刀"]


def test_backfill_does_not_recreate_reworded_or_deleted_words():
    sheet = {
        "s": [
            ["kanji", "仲", "tango", "仲<なか>良<よ>", "imi", "Přátelský", "備考", "pozor"],
            ["kanji", "仲", "tango", "仲<なか>間<ま>", "imi", "kamarád"],
        ]
    }
    parsed = parse_sheets(sheet)
    guid = parsed.vocab[0]["anki_guid"]
    # reworded in the app; the other word was deleted there
    state = _state(Item("w1", EntityType.vocab, {"kanji": "仲", "tango": "仲<なか>良<よ>し", "meaning": {"cs": "přátelský"}, "anki_guid": guid}))
    plan = plan_backfill(parsed, state, language="cs")
    [change] = plan.changes
    assert change.entity_id == "w1" and [n["text"] for n in change.data["notes"]] == ["pozor"]
    assert change.data["tango"] == "仲<なか>良<よ>し"
    assert not plan.added["words created"]
    assert plan.kept == ["仲 仲間: word not in the database, not created"]  # case-only meaning change not listed


def test_backfill_twice_changes_nothing():
    first = plan_backfill(parse_sheets(SHEET), _state(), language="cs")
    items = [Item(c.entity_id, c.entity_type, c.data) for c in first.changes]
    assert plan_backfill(parse_sheets(SHEET), _state(*items), language="cs").changes == []
