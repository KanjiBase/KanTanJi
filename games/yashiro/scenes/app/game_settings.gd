class_name GameSettings extends RefCounted
## The player's settings, kept in the save (SaveGame.data.settings) so they follow the account.

const LANGUAGES: PackedStringArray = ["en", "cs"]
const I18N_DIR: String = "res://i18n/"
## The game's tables: strings.csv (scenes) and client.csv (api/ messages), each imported per language.
const TABLES: PackedStringArray = ["strings", "client"]
const DEFAULT_SERVER: String = "http://localhost:3000"
## Time scale of the battle while a question is open (DESIGN.md "The game never stops").
const QUESTION_SCALE: float = 0.4
const CALM_SCALE: float = 0.2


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


## Registers every imported table once. A table not written yet (no CSV) is skipped quietly.
static func load_translations() -> void:
	for table: String in TABLES:
		for lang: String in LANGUAGES:
			var path: String = "%s%s.%s.translation" % [I18N_DIR, table, lang]
			if not ResourceLoader.exists(path):
				continue
			var t: Translation = load(path)
			if t != null:
				# The server keeps a set, so registering the cached resource again changes nothing.
				TranslationServer.add_translation(t)


static func calm() -> bool:
	return bool(value("calm", false))


static func question_scale(is_calm: bool) -> float:
	return CALM_SCALE if is_calm else QUESTION_SCALE


static func server() -> String:
	var s: String = str(value("server", ""))
	return s if s != "" else DEFAULT_SERVER


static func sfx_on() -> bool:
	return bool(value("sfx", true))


static func music_on() -> bool:
	return bool(value("music", true))
