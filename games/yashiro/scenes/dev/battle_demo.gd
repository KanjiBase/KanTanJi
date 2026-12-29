extends Node
## A bot plays a map offline through the real UI (taps, the menus, the question panel), for Movie
## Maker and for watching the game feel:
##   godot --path games/yashiro --write-movie shots/battle.png --fixed-fps 30 --quit-after 1800 \
##         res://scenes/dev/battle_demo.tscn -- --offline
## Options after `--`: map=<id>, speed=<x> (sim speed outside questions), accuracy=<0..1>,
## seed=<n>, log (prints the run's state every 300 frames), shots=<dir> (saves a PNG at each key moment: prepare, question, shatter, ability,
## boss, end, results).

const BATTLE: PackedScene = preload("res://scenes/battle/battle.tscn")
const RESULTS: PackedScene = preload("res://scenes/results/results.tscn")
## The typical player of sim/bot.gd, sped up so a run fits a short film.
const REACT_SECONDS: float = 0.7
const ANSWER_SECONDS: float = 1.1
const MENU_SECONDS: float = 0.45
const TYPE_SECONDS: float = 0.09
const BUILD_ORDER: PackedStringArray = ["archer", "onmyoji", "archer", "monk", "miko", "onmyoji", "archer", "monk"]
const PREFERRED_BRANCH: Dictionary = {"archer": "a", "onmyoji": "a", "monk": "b", "miko": "b"}

var map_id: String = "bamboo_grove"
var speed: float = 2.5
var accuracy: float = 0.8
var rng_seed: int = 3
var shots_dir: String = ""
var log_state: bool = false

var battle: Battle
var _rng := RandomNumberGenerator.new()
var _wait: float = 1.5
var _pending_menu: String = ""
var _answering: bool = false
var _pad_order: PackedStringArray = PackedStringArray()
var _shot_taken: Dictionary = {}
var _frame: int = 0


func _ready() -> void:
	for arg: String in OS.get_cmdline_user_args():
		if arg == "log":
			log_state = true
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
		print("f%d t=%.0f %s w%d lives=%d spirit=%d towers=%d yokai=%d combo=%.1f asked=%d panel=%d" % [_frame, r.time,
			r.phase, r.wave, r.lives, r.spirit, r.towers.size(), r.yokai.size(), r.combo, Session.asked_counts().size(), battle.panel.flow.state])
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
	if run.phase != &"prepare" and run.phase != &"wave":
		return
	_act(run)
	_wait = REACT_SECONDS


func _act(run: Run) -> void:
	var urgent: Yokai = _shield_target(run, 0.5)
	if urgent != null:
		_tap_yokai(urgent)
		return
	if _build(run) or _upgrade(run):
		return
	if run.phase == &"wave":
		for t: Tower in run.towers:
			if run.can("cast", str(t.uid)) == "" and run.yokai.size() >= 3:
				battle.tap(battle.pad_view(t.pad_id).position + PadView.BADGE_OFFSET)
				return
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
		if run.can("build", pad_id + ":" + tower_id) == "" and battle.actions.cooldown_left("build", pad_id) <= 0.0:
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
	if run.can("upgrade", key) != "":
		return false
	battle.tap(battle.pad_view(best.pad_id).position)
	_pending_menu = press
	_wait = MENU_SECONDS
	return true


func _shield_target(run: Run, min_progress: float) -> Yokai:
	var best: Yokai = null
	var best_p: float = -1.0
	for y: Yokai in run.yokai:
		if y.shield_layers <= 0 or y.item == "" or not Tasks.can_ask(y.item, Session.asked_counts()):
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
	if run.phase == &"prepare" and run.wave == 1 and run.prepare_left < 7.0:
		_snap("prepare")
	if run.phase == &"wave" and run.wave == 1 and run.yokai.size() >= 2:
		_snap("first_wave")
	for y: Yokai in run.yokai:
		if y.is_boss() and run.progress(y) > 0.12:
			_snap("boss")
	if run.stats["shields_broken"] >= 1 and not _shot_taken.has("shatter"):
		_snap("shatter")
	if run.stats["abilities_cast"] >= 1 and not _shot_taken.has("ability"):
		_snap("ability")
	if run.phase == &"won" or run.phase == &"lost":
		_snap("end")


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
