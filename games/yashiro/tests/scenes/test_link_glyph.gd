extends GutTest
## The kanji-link thread flashes the kanji two words share. The server names only an opaque
## family id per distinct kanji, in the order the kanji appear in the word, so the battle reads
## the kanji off the word's surface (known from a solution).


func test_the_family_names_its_kanji_by_place() -> void:
	assert_eq(Battle.shared_kanji("電車", PackedStringArray(["f1", "f2"]), "f2"), "車")
	assert_eq(Battle.shared_kanji("電車", PackedStringArray(["f1", "f2"]), "f1"), "電")


func test_kana_and_repeated_kanji_are_skipped() -> void:
	assert_eq(Battle.shared_kanji("食べ物", PackedStringArray(["a", "b"]), "b"), "物")
	assert_eq(Battle.shared_kanji("人人", PackedStringArray(["p"]), "p"), "人")


func test_nothing_is_guessed_when_the_surface_does_not_match_the_families() -> void:
	assert_eq(Battle.shared_kanji("電車", PackedStringArray(["f1"]), "f1"), "", "one family for two kanji")
	assert_eq(Battle.shared_kanji("電車", PackedStringArray(["f1", "f2"]), "f9"), "", "not this word's family")


func test_the_offline_server_gives_one_family_per_distinct_kanji() -> void:
	var t := OfflineTransport.new()
	for w: Dictionary in t._words:
		var kanji: Dictionary = {}
		for ch: String in str(w["surface"]):
			if ch.unicode_at(0) >= 0x4E00 and ch.unicode_at(0) <= 0x9FFF:
				kanji[ch] = true
		assert_eq((w["families"] as PackedStringArray).size(), kanji.size(), str(w["surface"]))
