from kanjibase.domain.diff import diff, merge3


def test_diff_expands_meanings_and_lists():
    before = {"char": "一", "meaning": {"cs": "jedna"}, "onyomi": ["イチ"]}
    after = {"char": "一", "meaning": {"cs": "jedna, první", "en": "one"}, "onyomi": ["イチ", "イツ"]}
    changes = {c.field: c for c in diff(before, after)}
    assert set(changes) == {"meaning.cs", "meaning.en", "onyomi"}
    assert changes["onyomi"].added == [{"text": "イツ", "significance": 0}] and changes["onyomi"].removed == []
    assert changes["meaning.en"].before is None


def test_reading_importance_shows_as_a_changed_item():
    before = {"onyomi": ["ヒャク", "ビャク"]}
    after = {"onyomi": [{"text": "ヒャク", "significance": 0}, {"text": "ビャク", "significance": 1}]}
    [change] = diff(before, after)
    assert change.added == [{"text": "ビャク", "significance": 1}]
    assert change.removed == [{"text": "ビャク", "significance": 0}]
    # Only the stored form differs: no change.
    assert not diff(before, {"onyomi": [{"text": "ヒャク", "significance": 0}, {"text": "ビャク", "significance": 0}]})


def test_diff_handles_falsy_values_and_creation():
    assert [c.field for c in diff({"radical": 0}, {"radical": None})] == ["radical"]
    assert {c.field for c in diff(None, {"char": "一", "meaning": {"cs": "x"}})} == {"char", "meaning.cs"}


def test_merge3_combines_disjoint_edits():
    base = {"a": 1, "b": 1}
    result = merge3(base, {"a": 2, "b": 1}, {"a": 1, "b": 3})
    assert result.clean and result.merged == {"a": 2, "b": 3}


def test_merge3_reports_overlapping_edits():
    result = merge3({"a": 1}, {"a": 2}, {"a": 3})
    assert result.conflicts == ["a"]
    assert merge3({"a": 1}, {"a": 2}, {"a": 2}).clean


def test_merge3_merges_dict_fields_key_by_key():
    base = {"meaning": {"cs": "jedna", "en": "one"}}
    head = {"meaning": {"cs": "jednička", "en": "one"}}
    proposed = {"meaning": {"cs": "jedna", "en": "one, single", "hr": "jedan"}}
    result = merge3(base, head, proposed)
    assert result.clean
    assert result.merged == {"meaning": {"cs": "jednička", "en": "one, single", "hr": "jedan"}}


def test_merge3_names_the_conflicting_language():
    result = merge3({"meaning": {"cs": "a"}}, {"meaning": {"cs": "b"}}, {"meaning": {"cs": "c", "en": "x"}})
    assert result.conflicts == ["meaning.cs"]
    assert result.merged == {"meaning": {"cs": "b", "en": "x"}}


def test_merge3_drops_a_language_only_one_side_removed():
    result = merge3({"meaning": {"cs": "a", "en": "x"}}, {"meaning": {"cs": "b", "en": "x"}}, {"meaning": {"cs": "a"}})
    assert result.clean and result.merged == {"meaning": {"cs": "b"}}
