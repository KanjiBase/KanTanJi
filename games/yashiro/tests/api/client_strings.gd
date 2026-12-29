extends RefCounted
## The client's player-facing strings, read straight from i18n/client.csv so the tests do not
## depend on the project registering the imported translations.

const PATH := "res://i18n/client.csv"
const LOCALES: Array[String] = ["en", "cs"]

var _added: Array[Translation] = []
var _locale: String = ""


## {key: {"en": …, "cs": …}}
static func rows() -> Dictionary:
	var out := {}
	var file := FileAccess.open(PATH, FileAccess.READ)
	var header := file.get_csv_line()
	while not file.eof_reached():
		var line := file.get_csv_line()
		if line.size() < header.size() or line[0] == "":
			continue
		var row := {}
		for i in range(1, header.size()):
			row[header[i]] = line[i]
		out[line[0]] = row
	return out


## Adds the table to TranslationServer in the given locale until remove().
func add(locale: String = "en") -> void:
	var table := rows()
	for code in LOCALES:
		var translation := Translation.new()
		translation.locale = code
		for key: String in table:
			translation.add_message(key, table[key][code])
		TranslationServer.add_translation(translation)
		_added.append(translation)
	_locale = TranslationServer.get_locale()
	TranslationServer.set_locale(locale)


func remove() -> void:
	for translation in _added:
		TranslationServer.remove_translation(translation)
	_added.clear()
	TranslationServer.set_locale(_locale)
