extends Node
## The game's entry: language, look, the offline switch and the save; then one screen at a time
## (title → connect → maps → battle → results, and the shrine).

const TITLE: PackedScene = preload("res://scenes/title/title.tscn")
const CONNECT: PackedScene = preload("res://scenes/connect/connect_screen.tscn")
const MAPS: PackedScene = preload("res://scenes/maps/map_select.tscn")
const BATTLE: PackedScene = preload("res://scenes/battle/battle.tscn")
const RESULTS: PackedScene = preload("res://scenes/results/results.tscn")
const SHRINE: PackedScene = preload("res://scenes/shrine/shrine.tscn")
const SESSION_SIZE: int = 30

var sounds: SoundBank
var screen: Node
var ready_done: bool = false


func _ready() -> void:
	sounds = SoundBank.new()
	add_child(sounds)
	if OfflineMode.requested(OS.get_cmdline_user_args(), OS.is_debug_build(), false):
		OfflineMode.enable()
	await SaveGame.load_save()
	if not OfflineMode.is_on() and OfflineMode.requested(PackedStringArray(), OS.is_debug_build(), bool(GameSettings.value("dev_offline", false))):
		OfflineMode.enable()
		await SaveGame.load_save()
	GameSettings.apply_language()
	if OfflineMode.is_on():
		OfflineMode.transport.language = GameSettings.language()
	elif not Connect.is_connected_to_server():
		Connect.from_web_page()
	ready_done = true
	go_title()


func connected() -> bool:
	return OfflineMode.is_on() or Connect.is_connected_to_server()


func go_title() -> void:
	_show(TITLE)
	sounds.music(&"music.shrine")


func go_connect() -> void:
	_show(CONNECT)


func go_maps(message: String = "") -> void:
	var maps: Node = _show(MAPS)
	if message != "":
		maps.call(&"say", message)
	sounds.music(&"music.shrine")


func go_shrine() -> void:
	_show(SHRINE)


## Starts a run: the loadout from what the shop says is owned and what was set up at the shrine,
## then a session of words. The charms taken along are used up once the session is there.
func play(map_id: String) -> void:
	var catalogue: Dictionary = await Shop.catalogue(true)
	var owned: Dictionary = {} if catalogue.has("error") else Loadout.owned_from_catalogue(catalogue)
	var shrine := ShrineState.current()
	var loadout: Loadout = shrine.loadout_for(owned, ShrineState.today())
	var items: Array[ItemInfo] = await Session.start(SESSION_SIZE)
	if items.is_empty():
		go_maps(ErrorText.describe(Session.last_error))
		return
	await use_charms(loadout, Shop)
	shrine.run_started(loadout)
	shrine.store()
	SaveGame.store()
	var battle := BATTLE.instantiate() as Battle
	battle.setup(map_id, items, loadout, int(Time.get_unix_time_from_system()))
	battle.finished.connect(go_results)
	sounds.stop_music()
	_replace(battle)


## Spends one copy of each charm in the loadout through `shop` (the Shop autoload); one the server
## will not spend (none left, no reply) does not go along.
static func use_charms(loadout: Loadout, shop: Node) -> void:
	var kept := PackedStringArray()
	for charm_id: String in loadout.charms:
		var reply: Dictionary = await shop.use(charm_id)
		if not reply.has("error"):
			kept.append(charm_id)
	loadout.charms = kept


func go_results(summary: Dictionary) -> void:
	var results: Node = _show(RESULTS)
	results.call(&"show_summary", summary)


func _show(scene: PackedScene) -> Node:
	var node: Node = scene.instantiate()
	_replace(node)
	return node


func _replace(node: Node) -> void:
	if screen != null:
		screen.queue_free()
	screen = node
	if "main" in node:
		node.set(&"main", self)
	add_child(node)
