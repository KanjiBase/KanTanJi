extends Node
## Dev check against a real server: starts a session, asks one question, answers it with the
## first option, finishes, and prints each reply. Not part of the tests (it needs a server).
##
## user://dev.cfg:
##   [dev]
##   url="http://localhost:8010"
##   token="ktj_…"
##
##   godot --headless --path games/yashiro res://scenes/dev/api_probe.tscn

const CONFIG := "user://dev.cfg"


func _ready() -> void:
	get_tree().quit(await _probe())


func _probe() -> int:
	var config := ConfigFile.new()
	if config.load(CONFIG) != OK:
		printerr("No %s (%s); see the top of api_probe.gd." % [CONFIG, ProjectSettings.globalize_path(CONFIG)])
		return 2
	Api.base_url = str(config.get_value("dev", "url", ""))
	Api.token = str(config.get_value("dev", "token", ""))
	print("server: ", Api.base_url)

	var me: Dictionary = await Api.request(HTTPClient.METHOD_GET, "/me")
	print("me: ", me)
	if me.has("error"):
		return 1

	var items: Array[ItemInfo] = await Session.start(5)
	if items.is_empty():
		printerr("start: no items ", Session.last_error)
		return 1
	for info in items:
		print("item: %s %s kind=%s level=%d families=%s" % [info.item, info.standing, info.kind, info.level, info.families])

	var question: Dictionary = await Session.ask(items[0].item, "meaning", "choice")
	print("question: ", question)
	if question.has("error") or question.get("options", []).is_empty():
		return 1

	var answer: Dictionary = await Session.answer(question["question_id"], question["options"][0]["id"])
	print("answer: ", answer)

	var finished: Dictionary = await Session.finish()
	print("finish: ", finished)
	return 1 if answer.has("error") or finished.has("error") else 0
