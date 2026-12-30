"""Source tags (Genki / JLPT / WaniKani): index, backfill, import hook, checks, Genki import."""

from kanjibase.checks.engine import run_checks
from kanjibase.db.models import ChangeOp
from kanjibase.domain.documents import EntityType, validate_document
from kanjibase.domain.state import ContentState, Item
from kanjibase.domain.tagging import TagIndex, normalise_tags, variants, word_key
from kanjibase.external.reference import ReferenceData
from kanjibase.external.tag_sources import compile_genki, compile_jlpt, compile_wanikani, parse_genki
from kanjibase.importers.genki import CREATED, FOUND, SKIPPED, align_markup, plan_genki_import
from kanjibase.importers.planner import plan_import
from kanjibase.importers.sheet_rows import parse_sheets
from kanjibase.importers.tags import plan_tag_backfill, tag_changes
from kanjibase.services.proposals import ChangeInput

GENKI_CSV = """おはよう,お早う,Good morning,0
ありがとう,,Thank you,0,děkuji
いってらしゃい,,Please leave home and come back,0
よん;し;よ,四,4,0
〜ご,〜語,language,1
（〜を）ください,,Please give me...,2
きれい（な）,,beautiful; clean,5
あまり+ negative,,not much,3
LL（エルエル）,,language lab,3
あおい,青い,blue,9
たべる,食べる,to eat,3
たべる,食べる,to eat,8
ねこ,猫,cat,4
たからくじ,宝くじ,lottery,17
やせる,,to lose weight,7,zhubnout,痩せる
わかる,,to understand,4,,分かる
だいじょうぶ,大丈夫,It's okay.,5
"""

JLPT_N5 = """expression,reading,meaning,tags,guid
青い,あおい,blue,Genki Genki_Ln.9 JLPT JLPT_N5,a
食べる,たべる,to eat,Genki_Ln.3 JLPT_N5,b
行く,いく; ゆく,to go,JLPT_N5,c
ラジオ,ラジオ,radio,Genki_Ln.14 JLPT_N5,d
"""
JLPT_N4 = """expression,reading,meaning,tags,guid
食べる,たべる,to eat,JLPT_N4,e
～円,～えん,yen,JLPT_N4,f
"""
KANJI_DATA = {"青": {"jlpt_new": 5, "wk_level": 2}, "食": {"jlpt_new": 5, "wk_level": 7}, "猫": {"jlpt_new": None, "wk_level": None}}


def _index() -> TagIndex:
    return TagIndex.from_sources([
        compile_genki(GENKI_CSV),
        compile_jlpt({5: JLPT_N5, 4: JLPT_N4}, KANJI_DATA),
        compile_wanikani(KANJI_DATA, [
            {"object": "vocabulary", "data": {"level": 3, "characters": "青い", "readings": [{"reading": "あおい", "accepted_answer": True}]}},
            {"object": "kana_vocabulary", "data": {"level": 5, "characters": "ラジオ"}},
        ]),
    ])


def K(char, **extra):
    return Item(f"k-{char}", EntityType.kanji, validate_document(EntityType.kanji, {"char": char, **extra}))


def V(id_, tango, kanji=None, **extra):
    return Item(id_, EntityType.vocab, validate_document(EntityType.vocab, {"tango": tango, "kanji": kanji, **extra}))


# -- tags and keys ------------------------------------------------------------
def test_tags_are_normalised_in_documents():
    doc = validate_document(EntityType.vocab, {"tango": "x", "tags": ["mine", "wk:12", " jlpt:N5 ", "genki:L09", "wk:3", "jlpt:N5"]})
    assert doc["tags"] == ["genki:L09", "jlpt:N5", "wk:3", "wk:12", "mine"]
    assert validate_document(EntityType.vocab, {"tango": "x"})["tags"] == []
    assert normalise_tags(["jlpt:N1", "jlpt:N5"]) == ["jlpt:N5", "jlpt:N1"]


def test_word_keys_ignore_markup_and_script():
    assert word_key("青<あお>い") == ("青い", "あおい")
    assert word_key("<時計><とけい>") == ("時計", "とけい")
    assert word_key("テレビ") == ("テレビ", "てれび")
    assert word_key("〜語＜ご＞") == ("語", "ご")
    assert variants("足; 脚", "あし") == [("足", "あし"), ("脚", "あし")]
    assert variants("行く", "いく; ゆく") == [("行く", "いく"), ("行く", "ゆく")]
    assert variants("ございます (かん)", "ございます (かん)") == [("ございます", "ございます")]


def test_index_knows_words_by_spelling_and_reading():
    index = _index()
    assert index.namespaces == {"genki", "jlpt", "wk"}
    assert index.for_word("青<あお>い") == {"genki:L09", "jlpt:N5", "wk:3"}
    assert index.for_word("食<た>べる") == {"genki:L03", "genki:L08", "jlpt:N5"}  # easiest JLPT level wins
    assert index.for_word("行<ゆ>く") == {"jlpt:N5"}
    assert index.for_word("ラジオ") == {"jlpt:N5", "wk:5"}
    assert index.for_word("おはよう") == {"genki:L00"}  # Genki's kana form of お早う
    assert index.for_word("青<せい>") == set()  # same spelling, other reading: not the same word
    assert index.expected("kanji", {"char": "食"}) == {"jlpt:N5", "wk:7"}
    assert index.expected("kanji", {"char": "猫"}) == set()


def test_add_missing_only_adds_and_stale_only_reports():
    index = _index()
    data, added = index.add_missing("vocab", {"tango": "青<あお>い", "tags": ["mine", "jlpt:N4"]})
    assert added == ["genki:L09", "jlpt:N5", "wk:3"]
    assert data["tags"] == ["genki:L09", "jlpt:N5", "jlpt:N4", "wk:3", "mine"]
    assert index.stale("vocab", data) == ["jlpt:N4"]
    same, none = index.add_missing("vocab", data)
    assert none == [] and same is data


def test_missing_lists_leave_their_namespace_alone():
    index = TagIndex.from_sources([compile_genki(GENKI_CSV)])
    assert index.stale("vocab", {"tango": "青<あお>い", "tags": ["genki:L09", "jlpt:N1", "wk:60"]}) == []
    assert not TagIndex()
    assert tag_changes([ChangeInput(ChangeOp.create, EntityType.vocab, "x", {"tango": "青<あお>い"})], TagIndex())[0].data == {"tango": "青<あお>い"}


# -- backfill and imports -----------------------------------------------------
def test_backfill_adds_keeps_manual_and_is_idempotent():
    state = ContentState([K("青"), V("w1", "青<あお>い", "青", tags=["mine"]), V("w2", "青<せい>", "青")])
    plan = plan_tag_backfill(state, _index())
    by_id = {c.entity_id: c.data for c in plan.changes}
    assert by_id["k-青"]["tags"] == ["jlpt:N5", "wk:2"]
    assert by_id["w1"]["tags"] == ["genki:L09", "jlpt:N5", "wk:3", "mine"]
    assert "w2" not in by_id and plan.untagged["vocab"] == 1
    assert plan.added == {"genki": 1, "jlpt": 2, "wk": 2}

    merged = ContentState([Item(c.entity_id, c.entity_type, c.data) for c in plan.changes] + [state.get("w2")])
    assert plan_tag_backfill(merged, _index()).changes == []


def test_sheet_import_tags_new_entries_and_keeps_existing_tags():
    sheet = {"s": [["kanji", "青", "imi", "modrá"], ["kanji", "青", "tango", "青<あお>い", "imi", "modrý"]]}
    head = ContentState([K("青", tags=["wk:2", "mine"]), V("w1", "青<あお>い", "青", tags=["mine"], meaning={"cs": "modrý"})])
    plan = plan_import(parse_sheets(sheet), head, language="cs", tags=None)
    for change in plan.changes:  # without lists the tags pass through untouched
        assert "mine" in change.data["tags"]

    plan = plan_import(parse_sheets(sheet), ContentState(), language="cs", tags=_index())
    created = {c.data.get("char") or c.data["tango"]: c.data["tags"] for c in plan.changes}
    assert created == {"青": ["jlpt:N5", "wk:2"], "青<あお>い": ["genki:L09", "jlpt:N5", "wk:3"]}


def test_checks_offer_missing_tags_and_report_stale_ones():
    reference = ReferenceData(tags=_index())
    state = ContentState([V("w1", "青<あお>い", tags=["jlpt:N1"], kanji="青"), K("青", tags=["jlpt:N5", "wk:2"])])
    findings = {f.rule: f for f in run_checks(state, reference, rules=["tags.missing", "tags.stale"]).findings}
    assert findings["tags.missing"].fix.safe and findings["tags.missing"].fix.data["tags"] == ["genki:L09", "jlpt:N5", "jlpt:N1", "wk:3"]
    assert findings["tags.stale"].fix.safe is False and findings["tags.stale"].fix.data["tags"] == []
    assert run_checks(state, ReferenceData(), rules=["tags.missing", "tags.stale"]).findings == []


# -- Genki --------------------------------------------------------------------
def test_genki_list_notation():
    genki = parse_genki(GENKI_CSV)
    entries = {e.surface: e for e in genki.entries}
    assert "いってらっしゃい" in entries  # typo fixed
    assert entries["四"].reading == "よん" and entries["四"].alternatives == ["し", "よ"]
    assert entries["語"].affix and entries["語"].reading == "ご"
    assert not entries["ください"].affix and entries["ください"].notes
    assert entries["きれい"].na_adjective
    assert entries["あまり"].notes == ["+ negative"]
    assert entries["LL"].reading == "エルエル"
    assert entries["食べる"].lessons == [3, 8] and entries["食べる"].rows == [11, 12]
    assert any("duplicate" in message for _, message in genki.issues)


def test_align_markup_uses_kana_as_anchors(reference):
    assert align_markup("宝くじに当たる", "たからくじにあたる", reference) == ("宝<たから>くじに当<あ>たる", True)
    markup, sure = align_markup("結婚する", "けっこんする", reference)
    assert markup.endswith("する") and sure
    assert align_markup("食べる", "のむ", reference) == (None, False)


def test_genki_import_creates_only_missing_words(reference):
    state = ContentState([K("青"), K("食"), K("宝"), V("w1", "青<あお>い", "青"), V("w2", "お早<はよ>う", "早")])
    hints = compile_jlpt({5: JLPT_N5}, {})["genki_hints"]
    plan = plan_genki_import(parse_genki(GENKI_CSV), state, reference, language="cs", genki_hints=hints, tags=_index())
    status = {row.entry.surface: row.status for row in plan.rows}
    assert status["青い"] == FOUND and status["お早う"] == FOUND
    assert status["語"] == SKIPPED and status["LL"] == SKIPPED
    assert status["猫"] == SKIPPED  # no kanji entry for 猫
    assert status["ありがとう"] == CREATED and status["食べる"] == CREATED

    created = {c.data["tango"]: c.data for c in plan.changes}
    thanks = created["ありがとう"]
    assert thanks["kanji"] is None and thanks["anchor"] is None and thanks["meaning"] == {"cs": "děkuji", "en": "Thank you"}
    assert thanks["tags"] == ["genki:L00"]
    eat = next(d for t, d in created.items() if t.endswith("べる"))
    assert eat["kanji"] == "食" and eat["tags"] == ["genki:L03", "genki:L08", "jlpt:N5"] and eat["anki_guid"]
    assert created["きれい"]["labels"] == ["na"]
    assert ("ラジオ", "らじお", [14]) in plan.possibly_missing

    orphans = plan_genki_import(parse_genki(GENKI_CSV), state, reference, language="cs", allow_orphans=True)
    cat = next(c.data for c in orphans.changes if c.data["tango"].startswith("猫"))
    assert cat["kanji"] == "猫"


# -- listing by tag -----------------------------------------------------------
def test_search_lists_entries_by_tag_in_lesson_order():
    from kanjibase.domain.search import SearchIndex

    rows = [
        ("w1", "vocab", "x", {"tango": "青<あお>い", "meaning": {"en": "blue"}, "tags": ["genki:L09", "jlpt:N5"]}),
        ("w2", "vocab", "x", {"tango": "ありがとう", "meaning": {"en": "thanks"}, "tags": ["genki:L00"]}),
        ("w3", "vocab", "x", {"tango": "猫<ねこ>", "meaning": {"en": "cat"}, "tags": ["genki:L04", "jlpt:N5"]}),
        ("w4", "vocab", "x", {"tango": "行<い>く", "meaning": {"en": "go"}, "tags": ["jlpt:N5", "mine"]}),
        ("k1", "kanji", "青", {"char": "青", "tags": ["jlpt:N5", "wk:2"]}),
    ]
    index = SearchIndex(rows)
    assert index.search(EntityType.vocab, "", tag="genki") == ["w2", "w3", "w1"]  # by lesson
    assert index.search(EntityType.vocab, "", tag="GENKI:l04") == ["w3"]
    assert index.search(EntityType.vocab, "", tag="jlpt:N5") == ["w1", "w3", "w4"]
    assert index.search(EntityType.vocab, "", tag="mine") == ["w4"]
    assert index.search(EntityType.vocab, "", tag="gen") == []  # namespaces match whole
    assert index.search(EntityType.vocab, "cat", tag="jlpt:N5") == ["w3"]
    assert index.search(EntityType.vocab, "cat", tag="genki:L09") == []
    assert index.search(EntityType.kanji, "", tag="wk") == ["k1"]


def test_genki_kana_words_take_their_kanji_spelling(reference):
    state = ContentState([K("痩"), K("大", tags=[]), K("丈"), K("分"), V("w0", "大<おお>きい", "大"), V("w9", "分<わ>かる", "分")])
    plan = plan_genki_import(parse_genki(GENKI_CSV), state, reference, language="cs")
    rows = {row.entry.surface: row for row in plan.rows}
    created = {c.data["tango"]: c.data for c in plan.changes}
    slim = next(d for t, d in created.items() if t.endswith("せる"))
    assert slim["kanji"] == "痩" and slim["tango"].startswith("痩") and slim["meaning"] == {"cs": "zhubnout", "en": "to lose weight"}
    assert rows["わかる"].status == FOUND  # the database has 分かる
    okay = next(d for t, d in created.items() if "丈" in t)
    assert okay["kanji"] == "丈"  # the kanji without words gets it, not 大
    assert rows["ありがとう"].status == CREATED and created["ありがとう"]["kanji"] is None

    no_kanji = plan_genki_import(parse_genki(GENKI_CSV), ContentState([K("大")]), reference, language="cs")
    assert next(c.data for c in no_kanji.changes if c.data["meaning"].get("en") == "to lose weight")["tango"] == "やせる"
    assert parse_genki("やせる,,to lose weight,7").entries[0].kanji_spelling == ""


def test_genki_repair_moves_and_removes_earlier_copies(reference):
    from kanjibase.importers.genki import MOVED, REMOVED

    start = [K("痩"), K("大"), K("丈"), K("分"), V("w0", "大<おお>きい", "大"), V("w9", "分<わ>かる", "分")]
    earlier = [
        V("c1", "やせる", None, meaning={"en": "to lose weight"}, tags=["genki:L07"]),
        V("c2", "わかる", None, meaning={"en": "to understand"}),
        V("c3", "大<だい>丈<じょう>夫<ぶ>", "大", meaning={"en": "It's okay."}),
        V("c4", "わかる", None, meaning={"en": "typed by hand"}),
    ]
    state = ContentState(start + earlier)
    plan = plan_genki_import(parse_genki(GENKI_CSV), state, reference, language="cs", own={"c1", "c2", "c3", "c4"})
    by_id = {c.entity_id: c for c in plan.changes}
    assert by_id["c1"].op is ChangeOp.update and by_id["c1"].data["kanji"] == "痩" and by_id["c1"].data["tags"] == ["genki:L07"]
    assert by_id["c2"].op is ChangeOp.delete
    assert by_id["c3"].data["kanji"] == "丈" and by_id["c3"].data["tango"] == "大<だい>丈<じょう>夫<ぶ>"
    assert "c4" not in by_id and plan.untouched == ["わかる"]
    statuses = {row.entry.surface: row.status for row in plan.rows}
    assert statuses["やせる"] == MOVED and statuses["わかる"] == REMOVED

    # A second run over the repaired state changes none of those words.
    kept = [Item(c.entity_id, EntityType.vocab, c.data) for c in plan.changes if c.op is ChangeOp.update]
    after = ContentState([*start, *kept, earlier[3]])
    own = {item.id for item in kept} | {"c4"}
    again = plan_genki_import(parse_genki(GENKI_CSV), after, reference, language="cs", own=own)
    assert [c for c in again.changes if c.entity_id in own] == []


def test_same_kana_with_other_kanji_is_another_word(reference):
    csv_text = "そば,,near,4,vedle,側\nそば,,Japanese buckwheat noodle,15,pohanka,蕎麦\n"
    entries = parse_genki(csv_text).entries
    assert [(e.kanji_spelling, e.lessons) for e in entries] == [("側", [4]), ("蕎麦", [15])]

    # An earlier run merged both rows into one kana copy: the repair gives it one meaning.
    state = ContentState([K("側"), K("麦"), V("w1", "<蕎麦><そば>", "麦", meaning={"en": "soba"}),
                          V("c1", "そば", None, meaning={"en": "near; Japanese buckwheat noodle", "cs": "vedle; pohanka"},
                            tags=["genki:L04", "genki:L15", "mine"])])
    plan = plan_genki_import(parse_genki(csv_text), state, reference, language="cs", own={"c1"})
    (change,) = plan.changes
    assert change.entity_id == "c1" and change.data["kanji"] == "側"
    assert change.data["meaning"] == {"cs": "vedle", "en": "near"} and change.data["tags"] == ["genki:L04", "mine"]


def test_respelled_genki_words_keep_tags_of_kana_list_entries():
    head = "expression,reading,meaning,tags,guid\n"
    jlpt = {5: head + "いくら,いくら,how much,,a\n", 1: head + "かく,かく,thus,,b\n", 3: head + "描く,かく,to draw,,c\n"}
    genki = "いくら,,how much,2,kolik,幾ら\nかく,,to draw,15,kreslit,描く\n"
    index = TagIndex.from_sources([compile_genki(genki), compile_jlpt(jlpt, {})])
    assert index.for_word("幾<いく>ら") == {"genki:L02", "jlpt:N5"}
    # the list has 描く itself: its kana かく (another word) does not count
    assert index.for_word("描<か>く") == {"genki:L15", "jlpt:N3"}
    assert index.stale("vocab", {"tango": "幾<いく>ら", "tags": ["jlpt:N5"]}) == []


def test_a_run_of_kanji_is_split_by_their_own_readings_where_only_one_way_fits(reference):
    from kanjibase.external.alignment import split_by_kanji

    # Not as a whole word in the dictionary: rendaku and a small っ are allowed.
    assert split_by_kanji("伽噺", "とぎばなし", reference) == ["とぎ", "ばなし"]
    assert split_by_kanji("学校", "がっこう", reference) == ["がっ", "こう"]
    # Read as a whole (jukujikun), or no way at all: left to the run.
    assert split_by_kanji("一日", "ついたち", reference) is None
    assert split_by_kanji("大人", "おとな", reference) is None
    assert align_markup("お伽噺", "おとぎばなし", reference) == ("お伽<とぎ>噺<ばなし>", False)
