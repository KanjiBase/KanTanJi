extends Node
## Walks the real Main through its screens offline and saves a PNG of each, for judging the look:
##   godot --path games/yashiro --fixed-fps 30 --quit-after 1200 res://scenes/dev/screens_demo.tscn \
##         -- --offline shots=<dir> [lang=cs]

const MAIN: PackedScene = preload("res://scenes/main.tscn")
const STEPS: Array[String] = [
	"help", "title", "connect", "maps", "shrine", "shrine_talents", "shrine_omikuji", "card_tower",
	"card_yokai", "card_charm", "results",
]
## What the demo buys first, so the shrine shows owned upgrades, a talent path and charms.
const PURCHASES: PackedStringArray = [
	"shrine.torii", "shrine.lanterns", "talent.deep_well.1", "talent.deep_well.2", "talent.quick_mind.1",
	"charm.ofuda", "charm.ofuda", "charm.omamori.yakuyoke", "charm.suzu",
]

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
	SaveShim.set_value(HelpOverlay.SEEN_KEY, false)
	OfflineMode.transport.balance = 3000
	await Shop.catalogue(true)
	for item_id: String in PURCHASES:
		await Shop.buy(item_id)
	var shrine := ShrineState.current()
	shrine.charms = PackedStringArray(["charm.ofuda", "charm.omamori.yakuyoke"])
	shrine.wish = "break_15"
	shrine.store()
	for step: String in STEPS:
		match step:
			"help":
				main.go_title()
			"title":
				SaveShim.set_value(HelpOverlay.SEEN_KEY, true)
				main.go_title()
			"connect":
				main.go_connect()
			"maps":
				SaveGame.record_stars("bamboo_grove", 3)
				SaveGame.record_stars("mountain_pass", 2)
				SaveGame.open_map("castle_town")
				main.go_maps()
			"shrine":
				main.go_shrine()
			"shrine_talents":
				main.screen.call(&"show_section", "talents")
			"shrine_omikuji":
				main.screen.call(&"show_section", "charms")
				main.screen.call(&"_on_omikuji")
			"card_tower":
				main.go_shrine()
				await _frames(10)
				InfoCard.open(main.screen, &"tower", "archer")
			"card_yokai":
				main.go_maps()
				await _frames(10)
				InfoCard.open(main.screen, &"yokai", "nopperabo")
			"card_charm":
				main.go_shrine()
				await _frames(10)
				InfoCard.open_with_action(main.screen, &"charm", "charm.omamori.yakuyoke", tr("card.buy") % 60, tr("card.buy_sure") % 60)
			"results":
				await Session.start(30)
				main.go_results({"map_id": "bamboo_grove", "won": true, "stars": 2, "lives": 7, "right": 21, "wrong": 4,
					"missed": [{"surface": "電話", "reading": "でんわ", "meaning": "telephone"}, {"surface": "小さい", "reading": "ちいさい", "meaning": "small"}],
					"stats": {"shields_broken": 14, "kills": 63, "abilities_cast": 4}})
		await _frames(40)
		await _snap(step + ("_" + lang if lang != "" else ""))
	get_tree().quit()


func _frames(n: int) -> void:
	for i: int in n:
		await get_tree().process_frame


func _snap(name: String) -> void:
	if shots_dir == "":
		return
	await RenderingServer.frame_post_draw
	DirAccess.make_dir_recursive_absolute(shots_dir)
	get_viewport().get_texture().get_image().save_png("%s/%s.png" % [shots_dir, name])
