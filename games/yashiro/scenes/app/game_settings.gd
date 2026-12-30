class_name GameSettings extends RefCounted
## The player's settings, kept in the save (SaveGame.data.settings) so they follow the account.

const LANGUAGES: PackedStringArray = ["en", "cs"]
const I18N_DIR: String = "res://i18n/"
const DEFAULT_SERVER: String = "http://localhost:3000"


static func value(key: String, default: Variant) -> Variant:
	var settings: Variant = SaveGame.data.get("settings", {})
	if settings is Dictionary:
		return (settings as Dictionary).get(key, default)
	return default


## Changes one setting and syncs the save in the background.
static func change(key: String, new_value: Variant) -> void:
	SaveGame.set_setting(key, new_value)
	SaveGame.store()


static func language() -> String:
	var chosen: String = str(value("language", ""))
	if LANGUAGES.has(chosen):
		return chosen
	return default_language(OS.get_locale_language())


static func default_language(os_language: String) -> String:
	return os_language if LANGUAGES.has(os_language) else "en"


static func apply_language() -> void:
	load_translations()
	TranslationServer.set_locale(language())


## Registers every table in i18n/ once: each `<table>.csv` there is imported as one
## `<table>.<lang>.translation` per language, and every builder keeps its strings in its own table.
static func load_translations() -> void:
	for path: String in translation_paths():
		var t: Translation = load(path)
		if t != null:
			# The server keeps a set, so registering the cached resource again changes nothing.
			TranslationServer.add_translation(t)


static func translation_paths() -> PackedStringArray:
	var out := PackedStringArray()
	for file: String in DirAccess.get_files_at(I18N_DIR):
		if file.ends_with(".translation") and LANGUAGES.has(file.get_basename().get_extension()):
			out.append(I18N_DIR + file)
	out.sort()
	return out


static func calm() -> bool:
	return bool(value("calm", false))


## Time scale of the battle while a question is open (DESIGN.md "The game never stops"), from
## content so that the balance bot's clock uses the same number.
static func question_scale(is_calm: bool) -> float:
	return Rules.current.num("calm_time_scale" if is_calm else "question_time_scale")


static func server() -> String:
	var s: String = str(value("server", ""))
	return s if s != "" else DEFAULT_SERVER


static func sfx_on() -> bool:
	return bool(value("sfx", true))


static func music_on() -> bool:
	return bool(value("music", true))
