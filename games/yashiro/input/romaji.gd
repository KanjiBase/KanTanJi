class_name Romaji
extends RefCounted
## Live romaji -> kana for typed answers, a port of frontend/src/lib/romaji.ts.
##
## Both are checked against data/romaji-fixtures.json, so a change here needs the same change
## there (and a fixture). Rules, as in the TypeScript:
## - Hepburn and the common Kunrei spellings: konnichiwa -> こんにちわ, shinbun -> しんぶん.
## - "nn" after ん is the second half of it (sennsei, kinn); before a vowel "nn" is ん + な/に/…,
##   so there ん needs an apostrophe: kin'en -> きんえん.
## - A syllable typed all in capitals becomes katakana (TEREBI -> テレビ, KO-HI- -> コーヒー):
##   grading tells the scripts apart, and players have no Japanese keyboard.
## - A trailing "n" stays latin until `final`, because it could still become な.

const KANA: Dictionary[String, String] = {
	"a": "あ", "i": "い", "u": "う", "e": "え", "o": "お",

	"ka": "か", "ki": "き", "ku": "く", "ke": "け", "ko": "こ",
	"ga": "が", "gi": "ぎ", "gu": "ぐ", "ge": "げ", "go": "ご",
	"kya": "きゃ", "kyu": "きゅ", "kyo": "きょ",
	"gya": "ぎゃ", "gyu": "ぎゅ", "gyo": "ぎょ",

	"sa": "さ", "si": "し", "shi": "し", "su": "す", "se": "せ", "so": "そ",
	"za": "ざ", "zi": "じ", "ji": "じ", "zu": "ず", "ze": "ぜ", "zo": "ぞ",
	"sha": "しゃ", "shu": "しゅ", "sho": "しょ",
	"sya": "しゃ", "syu": "しゅ", "syo": "しょ",
	"ja": "じゃ", "ju": "じゅ", "jo": "じょ",
	"jya": "じゃ", "jyu": "じゅ", "jyo": "じょ",
	"zya": "じゃ", "zyu": "じゅ", "zyo": "じょ",

	"ta": "た", "ti": "ち", "chi": "ち", "tu": "つ", "tsu": "つ", "te": "て", "to": "と",
	"da": "だ", "di": "ぢ", "du": "づ", "de": "で", "do": "ど",
	"cha": "ちゃ", "chu": "ちゅ", "cho": "ちょ",
	"tya": "ちゃ", "tyu": "ちゅ", "tyo": "ちょ",
	"dya": "ぢゃ", "dyu": "ぢゅ", "dyo": "ぢょ",

	"na": "な", "ni": "に", "nu": "ぬ", "ne": "ね", "no": "の",
	"nya": "にゃ", "nyu": "にゅ", "nyo": "にょ",

	"ha": "は", "hi": "ひ", "hu": "ふ", "fu": "ふ", "he": "へ", "ho": "ほ",
	"ba": "ば", "bi": "び", "bu": "ぶ", "be": "べ", "bo": "ぼ",
	"pa": "ぱ", "pi": "ぴ", "pu": "ぷ", "pe": "ぺ", "po": "ぽ",
	"hya": "ひゃ", "hyu": "ひゅ", "hyo": "ひょ",
	"bya": "びゃ", "byu": "びゅ", "byo": "びょ",
	"pya": "ぴゃ", "pyu": "ぴゅ", "pyo": "ぴょ",

	"ma": "ま", "mi": "み", "mu": "む", "me": "め", "mo": "も",
	"mya": "みゃ", "myu": "みゅ", "myo": "みょ",

	"ya": "や", "yu": "ゆ", "yo": "よ",

	"ra": "ら", "ri": "り", "ru": "る", "re": "れ", "ro": "ろ",
	"rya": "りゃ", "ryu": "りゅ", "ryo": "りょ",

	"wa": "わ", "wo": "を",

	# Small kana, typed with a leading x or l.
	"xa": "ぁ", "xi": "ぃ", "xu": "ぅ", "xe": "ぇ", "xo": "ぉ",
	"la": "ぁ", "li": "ぃ", "lu": "ぅ", "le": "ぇ", "lo": "ぉ",
	"xya": "ゃ", "xyu": "ゅ", "xyo": "ょ",
	"lya": "ゃ", "lyu": "ゅ", "lyo": "ょ",
	"xtu": "っ", "ltu": "っ", "xtsu": "っ", "ltsu": "っ",
	"xwa": "ゎ", "lwa": "ゎ",

	"-": "ー",
}

const MAX_KEY_LENGTH := 4
const VOWELS := "aiueo"


static func to_kana(input: String, final: bool = false) -> String:
	# Matched in lower case; the case of what was typed picks the script.
	var source := input.to_lower()
	var output := ""
	var index := 0
	var size := source.length()

	while index < size:
		var ch := source[index]
		var next := source[index + 1] if index + 1 < size else ""

		# Anything that is not a-z (kana, punctuation) passes straight through.
		if not _is_latin(ch) and ch != "-":
			output += input[index]
			index += 1
			continue

		if ch == "n":
			# The second n of an ん typed as "nn" (sennsei, kinn): the ん is written already, so
			# it is dropped once it cannot start な/にゃ/… any more.
			var after_n := output.ends_with("ん") or output.ends_with("ン")
			var cannot_start := final if next == "" else (not _is_vowel(next) and next != "y" and next != "'")
			if after_n and cannot_start:
				index += 1
				continue
			if next == "":
				if final:
					output += _written("ん", input, index, 1)
				else:
					output += input[index]
				index += 1
				continue
			if next == "'":
				output += _written("ん", input, index, 1)
				index += 2
				continue
			# Before a consonant "n" is ん; before a vowel or y it starts な/にゃ/…, so "nn"
			# makes ん of the first n only (konnichiwa -> こんにちわ).
			if not _is_vowel(next) and next != "y":
				output += _written("ん", input, index, 1)
				index += 1
				continue

		# A doubled consonant is a small tsu: "kko" -> っこ.
		if ch != "n" and not _is_vowel(ch) and next == ch:
			output += _written("っ", input, index, 1)
			index += 1
			continue

		var matched := false
		var length := mini(MAX_KEY_LENGTH, size - index)
		while length >= 1:
			var key := source.substr(index, length)
			if KANA.has(key):
				output += _written(KANA[key], input, index, length)
				index += length
				matched = true
				break
			length -= 1

		if not matched:
			# An unfinished syllable (a lone "k") is kept as typed, case and all, so the player
			# can finish it and its case still picks the script.
			output += input[index]
			index += 1

	return output


## True once no latin letter is left over.
static func is_fully_converted(value: String) -> bool:
	for i in value.length():
		if _is_latin(value[i].to_lower()):
			return false
	return true


## The kana for `length` typed letters from `from`: katakana when all of them were capitals.
static func _written(kana: String, input: String, from: int, length: int) -> String:
	var typed := input.substr(from, length)
	var capitals := typed != typed.to_lower() and typed == typed.to_upper()
	return to_katakana(kana) if capitals else kana


## Hiragana to katakana: ぁ..ゖ sit 0x60 below ァ..ヶ.
static func to_katakana(text: String) -> String:
	var out := ""
	for i in text.length():
		var code := text.unicode_at(i)
		out += String.chr(code + 0x60) if code >= 0x3041 and code <= 0x3096 else text[i]
	return out


static func _is_latin(ch: String) -> bool:
	return ch.length() == 1 and ch >= "a" and ch <= "z"


static func _is_vowel(ch: String) -> bool:
	return ch != "" and VOWELS.contains(ch)
