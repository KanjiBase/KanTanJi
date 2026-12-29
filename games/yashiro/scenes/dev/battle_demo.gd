extends Node
## A bot plays a map offline through the real UI (taps, the menus, the question panel, the wave
## buttons), for Movie Maker and for watching the game feel:
##   godot --path games/yashiro --write-movie shots/battle.png --fixed-fps 30 --quit-after 1800 \
##         res://scenes/dev/battle_demo.tscn -- --offline
## Options after `--`: map=<id> (any map, the three new ones included), speed=<x> (sim speed
## outside questions), accuracy=<0..1>, seed=<n>, log (prints the run's state every 300 frames),
## shots=<dir> (saves a PNG at each key moment: prepare, the build and tower menus, the start of
## a wave, a question, a shatter, a missed break healing, a tower threat, a called wave, weather,
## ability, boss, end, results), quit (quits once every moment it can reach was saved).
##
## The bot builds and upgrades in Prepare, then presses Start wave; in a wave it breaks shields
## only while it has focus, casts, and calls the next wave early when the board is nearly clear.

const BATTLE: PackedScene = preload("res://scenes/battle/battle.tscn")
const RESULTS: PackedScene = preload("res://scenes/results/results.tscn")
## The typical player of sim/bot.gd, sped up so a run fits a short film.
const REACT_SECONDS: float = 0.7
const ANSWER_SECONDS: float = 1.1
const MENU_SECONDS: float = 0.45
const TYPE_SECONDS: float = 0.09
## How long the bot looks at the Prepare strip before it starts the wave.
const PREPARE_LOOK_SECONDS: float = 1.2
const BUILD_ORDER: PackedStringArray = ["archer", "onmyoji", "archer", "monk", "miko", "onmyoji", "archer", "monk"]
const PREFERRED_BRANCH: Dictionary = {"archer": "a", "onmyoji": "a", "monk": "b", "miko": "b"}
const MOMENTS: PackedStringArray = ["prepare", "first_wave", "question", "missed_break", "threat"]
## INTEGRATION SHIM: the three new maps for the demo until content/maps has them (the rules
## builder's files). Same format as content/maps/*.json.
const SHIM_MAPS: Dictionary = {
	"festival_night": {
		"id": "festival_night", "night": true, "waves": 8, "unlock_after": "castle_town", "final_boss": "oni",
		"paths": [[[-60, 220], [700, 220], [700, 520], [1300, 520], [1300, 700], [1860, 700]],
			[[-60, 860], [640, 860], [640, 700], [1860, 700]]],
		"spawn_paths": [0, 1], "shrine": [1860, 700],
		"lanterns": [[500, 140], [1150, 440], [880, 790], [1560, 620]],
		"pads": [{"id": "p1", "x": 350, "y": 380}, {"id": "p2", "x": 900, "y": 360}, {"id": "p3", "x": 1120, "y": 380},
			{"id": "p4", "x": 1520, "y": 560}, {"id": "p5", "x": 300, "y": 690}, {"id": "p6", "x": 1600, "y": 860},
			{"id": "p7", "x": 1150, "y": 860}, {"id": "p8", "x": 450, "y": 560}, {"id": "p9", "x": 1650, "y": 400}],
	},
	"snow_temple": {
		"id": "snow_temple", "night": false, "waves": 8, "unlock_after": "festival_night", "final_boss": "oni",
		"paths": [[[-60, 180], [1500, 180], [1500, 480], [300, 480], [300, 780], [1860, 780]]],
		"spawn_paths": [0], "shrine": [1860, 780],
		"ice": [[900, 180, 80], [800, 480, 90], [1250, 780, 90]],
		"pads": [{"id": "p1", "x": 600, "y": 330}, {"id": "p2", "x": 1100, "y": 330}, {"id": "p3", "x": 1700, "y": 330},
			{"id": "p4", "x": 150, "y": 630}, {"id": "p5", "x": 700, "y": 630}, {"id": "p6", "x": 1200, "y": 630},
			{"id": "p7", "x": 1650, "y": 640}, {"id": "p8", "x": 900, "y": 900}],
	},
	"rashomon": {
		"id": "rashomon", "night": true, "waves": 8, "unlock_after": "snow_temple", "final_boss": "oni",
		"paths": [[[-60, 500], [400, 500], [400, 250], [1000, 250], [1000, 750], [1500, 750], [1500, 450], [1860, 450]],
			[[-60, 500], [1860, 450]]],
		"spawn_paths": [0], "flying_path": 1, "shrine": [1860, 450],
		"lanterns": [[700, 140], [1250, 620]],
		"pads": [{"id": "p1", "x": 250, "y": 330}, {"id": "p2", "x": 700, "y": 380}, {"id": "p3", "x": 700, "y": 120},
			{"id": "p4", "x": 1250, "y": 600}, {"id": "p5", "x": 1250, "y": 900}, {"id": "p6", "x": 1700, "y": 620},
			{"id": "p7", "x": 1700, "y": 280}, {"id": "p8", "x": 200, "y": 700}, {"id": "p9", "x": 600, "y": 880}],
	},
}

var map_id: String = "bamboo_grove"
var speed: float = 5.0
var accuracy: float = 0.8
var rng_seed: int = 3
var shots_dir: String = ""
var log_state: bool = false
var quit_when_done: bool = false

var battle: Battle
var _rng := RandomNumberGenerator.new()
var _wait: float = 1.5
var _pending_menu: String = ""
var _answering: bool = false
var _pad_order: PackedStringArray = PackedStringArray()
var _shot_taken: Dictionary = {}
var _frame: int = 0
var _prepare_look: float = 0.0
var _quitting: bool = false


func _ready() -> void:
	for arg: String in OS.get_cmdline_user_args():
		if arg == "log":
			log_state = true
		if arg == "quit":
			quit_when_done = true
		var kv: PackedStringArray = arg.split("=")
		if kv.size() != 2:
			continue
		match kv[0]:
			"map": map_id = kv[1]
			"speed": speed = float(kv[1])
			"accuracy": accuracy = float(kv[1])
			"seed": rng_seed = int(kv[1])
			"shots": shots_dir = kv[1]
	_rng.seed = rng_seed
	if Content.map(map_id).is_empty() and SHIM_MAPS.has(map_id):
		Content.maps[map_id] = SHIM_MAPS[map_id]
	OfflineMode.enable()
	GameSettings.apply_language()
	OfflineMode.transport.language = GameSettings.language()
	var items: Array[ItemInfo] = await Session.start(30)
	battle = BATTLE.instantiate() as Battle
	battle.setup(map_id, items, Loadout.full(), rng_seed)
	battle.speed = speed
	battle.finished.connect(_on_finished)
	add_child(battle)
	battle.panel.answered.connect(func(_r: Dictionary, _right: bool, _f: Vector2, _t: String, _s: Dictionary) -> void: _snap("answer"))
	_pad_order = _rank_pads()


func _process(delta: float) -> void:
	_frame += 1
	if battle == null or not is_instance_valid(battle) or battle.run == null:
		return
	_watch()
	if log_state and _frame % 300 == 0:
		var r: Run = battle.run
		print("f%d t=%.0f %s w%d lives=%d spirit=%d towers=%d yokai=%d combo=%.1f focus=%.1f asked=%d panel=%d" % [_frame, r.time,
			r.phase, r.wave, r.lives, r.spirit, r.towers.size(), r.yokai.size(), r.combo, RunShim.focus(r), r.asked.size(),
			battle.panel.flow.state])
	_wait -= delta
	if _wait > 0.0:
		return
	if _pending_menu != "":
		battle.menu.press(_pending_menu)
		_pending_menu = ""
		_wait = REACT_SECONDS
		return
	var flow: QuestionFlow = battle.panel.flow
	if flow.state == QuestionFlow.State.OPEN and not _answering:
		_snap("question")
		_answer(flow)
		return
	if flow.is_busy():
		return
	var run: Run = battle.run
	if run.phase == &"prepare":
		_prepare(run, delta)
	elif run.phase == &"wave":
		_fight(run)
	if _pending_menu == "":
		_wait = REACT_SECONDS


## In Prepare: build and upgrade while there is spirit for it, then look at the strip and start.
func _prepare(run: Run, delta: float) -> void:
	if _build(run) or _upgrade(run):
		_prepare_look = 0.0
		return
	_prepare_look += maxf(delta, REACT_SECONDS)
	if _prepare_look < PREPARE_LOOK_SECONDS:
		return
	_prepare_look = 0.0
	if shots_dir != "" and not _shot_taken.has("prepare"):
		_snap("prepare")
		return
	battle.hud.start_button().pressed.emit()


func _fight(run: Run) -> void:
	if RunShim.focus(run) >= 1.0:
		var urgent: Yokai = _shield_target(run, 0.5)
		if urgent != null:
			_tap_yokai(urgent)
			return
	for t: Tower in run.towers:
		if run.can("cast", str(t.uid)) == "" and run.yokai.size() >= 3:
			battle.tap(battle.pad_view(t.pad_id).position + PadView.BADGE_OFFSET)
			return
	if RunShim.can_call_next_wave(run) and run.yokai.size() <= 2 and run.lives >= run.max_lives - 2:
		_snap("call_wave")
		battle.hud.call_button().pressed.emit()
		return
	if RunShim.focus(run) >= 2.0:
		var any: Yokai = _shield_target(run, 0.0)
		if any != null:
			_tap_yokai(any)


func _answer(flow: QuestionFlow) -> void:
	_answering = true
	await get_tree().create_timer(ANSWER_SECONDS).timeout
	var key: Dictionary = OfflineMode.transport.answer_for(str(flow.question.get("question_id", "")))
	var right: bool = _rng.randf() < accuracy
	if flow.is_typed():
		var romaji: String = str(key.get("romaji", "")) if right else "zzz"
		for i: int in romaji.length():
			battle.panel.type_text(romaji[i])
			await get_tree().create_timer(TYPE_SECONDS).timeout
		battle.panel.submit_typed()
	else:
		var options: Array = flow.options()
		var pick: int = 0
		for i: int in options.size():
			var is_key: bool = str(options[i]["id"]) == str(key.get("option_id", ""))
			if is_key == right:
				pick = i
				if right or _rng.randf() < 0.5:
					break
		battle.panel.choose(pick)
	_answering = false
	_wait = REACT_SECONDS


func _tap_yokai(y: Yokai) -> void:
	var view: YokaiView = battle.yokai_view(y.uid)
	if view != null:
		battle.tap(view.centre())


func _build(run: Run) -> bool:
	var built: int = 0
	for t: Tower in run.towers:
		if not t.ruined:
			built += 1
	if built >= BUILD_ORDER.size():
		return false
	var tower_id: String = BUILD_ORDER[built]
	for pad_id: String in _pad_order:
		if RunShim.can(run, "build", pad_id + ":" + tower_id) == "" and run.cooldown_left("build", pad_id) <= 0.0:
			battle.tap(battle.pad_view(pad_id).position)
			_pending_menu = "build:" + tower_id
			_wait = MENU_SECONDS
			return true
	return false


func _upgrade(run: Run) -> bool:
	var best: Tower = null
	for t: Tower in run.towers:
		if not t.ruined and t.tier < 3 and (best == null or t.tier < best.tier):
			best = t
	if best == null:
		return false
	var key: String = str(best.uid)
	var press: String = "upgrade"
	if best.tier == 2:
		var branch: String = str(PREFERRED_BRANCH[best.tower_id])
		key += ":" + branch
		press = "upgrade:" + branch
	if RunShim.can(run, "upgrade", key) != "":
		return false
	battle.tap(battle.pad_view(best.pad_id).position)
	_pending_menu = press
	_wait = MENU_SECONDS
	return true


func _shield_target(run: Run, min_progress: float) -> Yokai:
	var best: Yokai = null
	var best_p: float = -1.0
	for y: Yokai in run.yokai:
		if y.shield_layers <= 0 or y.item == "" or not Tasks.can_ask(y.item, run.asked):
			continue
		var p: float = run.progress(y) + (0.3 if y.is_boss() else 0.0)
		if p >= min_progress and p > best_p:
			best = y
			best_p = p
	return best


func _rank_pads() -> PackedStringArray:
	var run: Run = battle.run
	var scores: Array = []
	for pad_id: String in run.pads():
		var at: Vector2 = run.pads()[pad_id]
		var covered: int = 0
		for p: int in run.path_count():
			var d: float = 0.0
			while d < run.path_length(p):
				if run.path_position(d, p).distance_to(at) <= 250.0:
					covered += 1
				d += 20.0
		scores.append([covered, pad_id])
	scores.sort_custom(func(a: Array, b: Array) -> bool: return int(a[0]) > int(b[0]))
	var out := PackedStringArray()
	for s: Array in scores:
		out.append(str(s[1]))
	return out


## Snapshots of the key moments, once each.
func _watch() -> void:
	var run: Run = battle.run
	if run.phase == &"wave" and run.yokai.size() >= 3:
		_snap("first_wave")
	if battle.menu.is_open():
		_snap("menu_" + battle.menu.open_for().get_slice(":", 0))
	for y: Yokai in run.yokai:
		if y.is_boss() and run.progress(y) > 0.12:
			_snap("boss")
		var view: YokaiView = battle.yokai_view(y.uid)
		if view != null and view.is_healing():
			_snap("missed_break")
	for pad_id: String in run.pads():
		if battle.pad_view(pad_id).is_threatened():
			_snap("threat")
	if battle.weather.glow() > 0.7:
		_snap("fireworks")
	if battle.weather.range_cut() > 0.0:
		_snap("blizzard")
	if battle.coins_flying() > 0 and run.stats["shields_broken"] >= 1:
		_snap("spirit")
	if run.stats["shields_broken"] >= 1 and not _shot_taken.has("shatter"):
		_snap("shatter")
	if run.stats["abilities_cast"] >= 1 and not _shot_taken.has("ability"):
		_snap("ability")
	if run.phase == &"won" or run.phase == &"lost":
		_snap("end")
	if quit_when_done and not _quitting and _all_taken():
		_quitting = true
		await get_tree().create_timer(0.5).timeout
		get_tree().quit()


func _all_taken() -> bool:
	for m: String in MOMENTS:
		if not _shot_taken.has(m):
			return false
	return true


func _snap(name: String) -> void:
	if shots_dir == "" or _shot_taken.has(name):
		return
	_shot_taken[name] = true
	await RenderingServer.frame_post_draw
	var img: Image = get_viewport().get_texture().get_image()
	DirAccess.make_dir_recursive_absolute(shots_dir)
	img.save_png("%s/%s_%s_f%05d.png" % [shots_dir, map_id, name, _frame])


func _on_finished(summary: Dictionary) -> void:
	print("battle_demo: ", JSON.stringify(summary))
	battle.queue_free()
	var results: Control = RESULTS.instantiate()
	add_child(results)
	results.call(&"show_summary", summary)
	await get_tree().create_timer(2.0).timeout
	_snap("results")
