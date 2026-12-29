extends Node
## Walks the real Main through its screens offline and saves a PNG of each, for judging the look:
##   godot --path games/yashiro --fixed-fps 30 --quit-after 400 res://scenes/dev/screens_demo.tscn \
##         -- --offline shots=<dir> [lang=cs]

const MAIN: PackedScene = preload("res://scenes/main.tscn")
const STEPS: Array[String] = ["title", "connect", "maps", "shrine", "results"]

var shots_dir: String = ""
var main: Node


func _ready() -> void:
	var lang: String = ""
	for arg: String in OS.get_cmdline_user_args():
		if arg.begins_with("shots="):
			shots_dir = arg.substr(6)
		elif arg.begins_with("lang="):
			lang = arg.substr(5)
	main = MAIN.instantiate()
	add_child(main)
	while not main.ready_done:
		await get_tree().process_frame
	if lang != "":
		GameSettings.change("language", lang)
		GameSettings.apply_language()
		OfflineMode.transport.language = lang
	for step: String in STEPS:
		match step:
			"title":
				main.go_title()
			"connect":
				main.go_connect()
			"maps":
				SaveGame.record_stars("bamboo_grove", 2)
				main.go_maps()
			"shrine":
				main.go_shrine()
			"results":
				await Session.start(30)
				main.go_results({"map_id": "bamboo_grove", "won": true, "stars": 2, "lives": 7, "right": 21, "wrong": 4,
					"missed": [{"surface": "電話", "reading": "でんわ", "meaning": "telephone"}, {"surface": "小さい", "reading": "ちいさい", "meaning": "small"}],
					"stats": {"shields_broken": 14, "kills": 63, "abilities_cast": 4}})
		for n: int in 40:
			await get_tree().process_frame
		await _snap(step + ("_" + lang if lang != "" else ""))
	get_tree().quit()


func _snap(name: String) -> void:
	if shots_dir == "":
		return
	await RenderingServer.frame_post_draw
	DirAccess.make_dir_recursive_absolute(shots_dir)
	get_viewport().get_texture().get_image().save_png("%s/%s.png" % [shots_dir, name])
