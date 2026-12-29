extends GutTest
## Every case of data/romaji-fixtures.json, the file the frontend's check:romaji runs too.

const FIXTURES := "res://../../data/romaji-fixtures.json"

var _fixtures: Dictionary


func before_all() -> void:
	var path := ProjectSettings.globalize_path(FIXTURES)
	var text := FileAccess.get_file_as_string(path)
	assert_ne(text, "", "fixtures readable at " + path)
	_fixtures = JSON.parse_string(text)


func test_the_fixture_file_has_cases() -> void:
	assert_gt(_fixtures.get("cases", []).size(), 50)
	assert_gt(_fixtures.get("fully_converted", []).size(), 5)


func test_romaji_to_kana_matches_every_fixture() -> void:
	for c: Dictionary in _fixtures["cases"]:
		var got := Romaji.to_kana(c["typed"], c["final"])
		var mode := "final" if c["final"] else "typing"
		assert_eq(got, c["kana"], "%s (%s)" % [c["typed"], mode])


func test_is_fully_converted_matches_every_fixture() -> void:
	for c: Dictionary in _fixtures["fully_converted"]:
		assert_eq(Romaji.is_fully_converted(c["text"]), c["converted"], c["text"])


func test_final_defaults_to_false_while_typing() -> void:
	assert_eq(Romaji.to_kana("hon"), "ほn")
