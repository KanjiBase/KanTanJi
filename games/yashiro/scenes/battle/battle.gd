class_name Battle extends Node2D
## One run on one map. Steps the sim at its fixed rate (slowed while a question is open), draws
## it from its state and events, and turns taps into questions and right answers into commands.
## It never changes the run except through those commands (see battle_actions.gd).
##
## Prepare waits for the player's Start wave; building, upgrading and repairing happen only
## then. During a wave the player breaks shields (each break question spends a focus charge),
## casts and may call the next wave early once all of this one has come on. A long press (or an
## i button in a menu) opens the info card of a yokai, tower, branch or charm.

signal finished(summary: Dictionary)

const MAX_STEPS_PER_FRAME: int = 6
const HIT_STOP_SECONDS: float = 0.04
const END_DELAY: float = 2.4
const YOKAI_POOL: int = 24
const TAP_YOKAI_RADIUS: float = 78.0
const TAP_PAD_RADIUS: float = 96.0
const LONG_PRESS_SECONDS: float = 0.45
const LONG_PRESS_SLOP: float = 24.0
## The flying answer: seconds per 1000 screen px, within these bounds.
const FLIGHT_SPEED: float = 0.42
const FLIGHT_MIN: float = 0.28
const FLIGHT_MAX: float = 0.5
const FLIGHTS: int = 3
## Each flying answer drags this many fading copies of itself behind it.
const GHOSTS: int = 2
const GHOST_LAG: float = 0.045
## Spirit won flies from where it was won into the HUD counter.
const COINS: int = 6
const COIN_RISE_SECONDS: float = 0.35
const COIN_FLY_SECONDS: float = 0.55
## The board is drawn at most this size and below the HUD's strip, so yokai on a path along the
## top edge stay clear of the HUD; it is centred in what is left of the screen.
const BOARD_MAX_SCALE: float = 0.9
const HUD_STRIP: float = 100.0
## While a question is open the board slides up so its target stays this far above the sheet.
const PAN_CLEARANCE: float = 70.0
const PAN_SPEED: float = 9.0
## A hit that lost at least this share to a resistance shows the resisted puff: half is the
## smallest resistance in content (kappa and nurikabe vs spirit, kitsune vs area), and each must
## be seen to be learned.
const RESISTED_SHOWN: float = 0.5
## Seconds between two resisted puffs on one yokai: a volley of arrows into a yurei says it once.
const RESISTED_GAP: float = 1.5
## How far a floating number rises over its life (effects.gd number()).
const HEALED_RISE: float = 70.0
## How far beside a yokai "Healed!" rises when its head carries labels.
const HEALED_SIDE: float = 110.0
const THREAT_TOAST_GAP: float = 2.0
const ABILITY_FX: Dictionary = {
	"kaburaya": "hit", "seiman": "lightning", "fudo_rope": "stun", "ama_no_iwato": "fire", "bonsho_toll": "stun",
}

## Dev scenes speed the sim up (it never changes what happens, only how fast it is shown).
var speed: float = 1.0
var map_id: String = "bamboo_grove"
var items: Array[ItemInfo] = []
var loadout: Loadout
var rng_seed: int = 1
var session: Node
var run: Run
var actions: BattleActions
var panel: QuestionPanel
var hud: BattleHud
var menu: ActionMenu
var board: Board
var weather: BoardWeather
var effects: BattleEffects
var sounds: SoundBank

var _map: Dictionary = {}
var _world: Node2D
var _overlay: Control
var _board_offset: Vector2 = Vector2.ZERO
var _pan: float = 0.0
var _track := PositionTrack.new()
var _views: Dictionary = {}
var _pool: Array[YokaiView] = []
var _dying: Array[YokaiView] = []
var _pads: Dictionary = {}
var _acc: float = 0.0
var _alpha: float = 0.0
var _hit_stop: float = 0.0
var _shake: float = 0.0
var _calm: bool = false
var _since_right: float = INF
var _ended: bool = false
var _end_left: float = 0.0
var _glyphs: Dictionary = {}
## Each word's surface as the server showed it in a solution, item → surface (for link kanji).
var _surfaces: Dictionary = {}
## Where the spirit of the next `spirit` event comes from (a broken shield, a kill), or INF.
var _spirit_from: Vector2 = Vector2.INF
var _spirit_big: bool = false
var _missed: Dictionary = {}
## When each yokai last showed the resisted puff, uid → run time.
var _puffed: Dictionary = {}
var _hints: Dictionary = {}
var _answers: Dictionary = {"right": 0, "wrong": 0}
var _flights: Array[Label] = []
var _ghosts: Array[Label] = []
var _flight_from: PackedVector2Array = PackedVector2Array()
var _flight_req: Array[Dictionary] = []
var _coins: Array[Label] = []
var _coin_t: PackedFloat32Array = PackedFloat32Array()
var _coin_from: PackedVector2Array = PackedVector2Array()
var _coin_next: int = 0
var _flash: ColorRect
var _cards: Control
var _tips_done: Dictionary = {}
var _leave_armed: float = 0.0
var _leave: Button
var _press_at: Vector2 = Vector2.INF
var _press_time: float = 0.0
var _press_long: bool = false
var _threat_toast_left: float = 0.0


## Call before adding to the tree.
func setup(for_map: String, run_items: Array[ItemInfo], run_loadout: Loadout, seed_value: int = 1) -> void:
	map_id = for_map
	items = run_items
	loadout = run_loadout
	rng_seed = seed_value


func _ready() -> void:
	if session == null:
		session = get_node(^"/root/Session")
	if loadout == null:
		loadout = Loadout.from_owned({})
	_calm = GameSettings.calm()
	_map = Content.map(map_id)
	run = Run.create(_map, items, loadout, rng_seed)
	actions = BattleActions.new(run)
	session.question_requested.connect(_on_question_requested)
	session.question_returned.connect(_on_question_returned)

	sounds = SoundBank.new()
	add_child(sounds)
	_world = Node2D.new()
	add_child(_world)
	_layout_board()
	get_viewport().size_changed.connect(_layout_board)
	board = Board.new()
	_world.add_child(board)
	board.build(_map)
	for pad_id: String in run.pads():
		var pv := PadView.new()
		pv.setup(pad_id, run.pads()[pad_id])
		board.entities.add_child(pv)
		_pads[pad_id] = pv
	for i: int in YOKAI_POOL:
		_pool.append(_new_view())
	effects = BattleEffects.new()
	effects.locate = _locate
	_world.add_child(effects)
	weather = BoardWeather.new()
	weather.lighten = board.lighten
	_world.add_child(weather)
	weather.setup(map_id)
	board.put_under_entities(weather.sky())
	if not board.night:
		var paper := CanvasLayer.new()
		paper.layer = 1
		paper.add_child(UiTheme.paper_overlay(0.1))
		add_child(paper)

	hud = BattleHud.new()
	add_child(_layer(4, hud))
	hud.start_wave_pressed.connect(_on_start_wave)
	hud.call_wave_pressed.connect(_on_call_wave)
	hud.reroll_pressed.connect(_on_reroll)
	hud.preview_pressed.connect(func(kind: StringName) -> void: open_info(&"yokai", String(kind)))
	hud.charm_pressed.connect(func(id: String) -> void: open_info(&"charm", id))
	hud.show_charms(loadout.charms)
	menu = ActionMenu.new()
	menu.picked.connect(_on_menu_picked)
	menu.info.connect(open_info)
	add_child(_layer(5, menu))
	panel = QuestionPanel.new()
	panel.session = session
	panel.answered.connect(_on_answered)
	panel.closed.connect(_on_panel_closed)
	panel.failed.connect(_on_question_failed)
	add_child(_layer(7, panel))
	_overlay = Control.new()
	_overlay.theme = UiTheme.shared()
	_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	_overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_layer(9, _overlay))
	_flash = ColorRect.new()
	_flash.set_anchors_preset(Control.PRESET_FULL_RECT)
	_flash.color = Color(1.0, 0.97, 0.85, 0.0)
	_flash.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_overlay.add_child(_flash)
	for i: int in FLIGHTS * (GHOSTS + 1):
		var l := UiTheme.label("", 64, UiTheme.GOLD, 12)
		l.visible = false
		l.size = Vector2(420, 80)
		l.pivot_offset = l.size / 2.0
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		_overlay.add_child(l)
		if i < FLIGHTS:
			_flights.append(l)
		else:
			_ghosts.append(l)
	_flight_from.resize(FLIGHTS)
	_flight_req.resize(FLIGHTS)
	for i: int in COINS:
		var c := UiTheme.label("", 60, UiTheme.GOLD, 12)
		c.visible = false
		c.size = Vector2(260, 80)
		c.pivot_offset = c.size / 2.0
		c.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		_overlay.add_child(c)
		_coins.append(c)
	_coin_t.resize(COINS)
	_coin_t.fill(-1.0)
	_coin_from.resize(COINS)
	# The info cards open above everything else.
	_cards = Control.new()
	_cards.theme = UiTheme.shared()
	_cards.set_anchors_preset(Control.PRESET_FULL_RECT)
	_cards.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_layer(11, _cards))
	_leave = UiTheme.button(tr("battle.leave"), 26)
	UiTheme.secondary_button(_leave)
	_leave.pressed.connect(_on_leave)
	hud.attach_leave(_leave)
	sounds.music(&"music.battle")


func _layer(index: int, child: Control) -> CanvasLayer:
	var layer := CanvasLayer.new()
	layer.layer = index
	layer.add_child(child)
	return layer


func _process(delta: float) -> void:
	_since_right += delta * panel.time_scale(_calm)
	if _leave_armed > 0.0:
		_leave_armed -= delta
		if _leave_armed <= 0.0:
			_leave.text = tr("battle.leave")
	_threat_toast_left = maxf(0.0, _threat_toast_left - delta)
	if _hit_stop > 0.0:
		_hit_stop -= delta
	else:
		_acc += delta * panel.time_scale(_calm) * speed
		var steps: int = 0
		while _acc >= Run.STEP and steps < MAX_STEPS_PER_FRAME:
			_acc -= Run.STEP
			steps += 1
			var events: Array[Dictionary] = run.step()
			_track.record(run.yokai)
			for e: Dictionary in events:
				_on_event(e)
			if _hit_stop > 0.0:
				_acc = 0.0
				break
		if steps == MAX_STEPS_PER_FRAME:
			_acc = 0.0
	_alpha = _acc / Run.STEP
	_draw_state(delta)
	var marked: bool = panel.is_busy() and not panel.flow.request.is_empty()
	if marked:
		effects.mark(true, _target_of(panel.flow.request))
	else:
		effects.mark(false)
	_pan_board(delta, _target_of(panel.flow.request) if marked else Vector2.INF)
	_advance_coins(delta)
	if _shake > 0.0:
		_shake = maxf(0.0, _shake - delta * 40.0)
	_world.position = _board_offset + Vector2(0.0, _pan) + Vector2(randf_range(-1.0, 1.0), randf_range(-1.0, 1.0)) * _shake
	if _flash.color.a > 0.0:
		_flash.color.a = maxf(0.0, _flash.color.a - delta * 1.6)
	if _press_at != Vector2.INF and not _press_long:
		_press_time += delta
		if _press_time >= LONG_PRESS_SECONDS:
			_press_long = true
			long_press(board.make_canvas_position_local(_press_at))
	if _ended:
		_end_left -= delta
		if _end_left <= 0.0 and _end_left > -1000.0:
			_end_left = -2000.0
			finished.emit(summary())


func _draw_state(delta: float) -> void:
	var flying: int = board.flying_path()
	var floor_y: float = label_floor()
	for y: Yokai in run.yokai:
		var view: YokaiView = _views.get(y.uid)
		if view == null:
			continue
		view.label_floor = floor_y
		view.position = _track.at(y.uid, _alpha)
		if y.path_index == flying:
			view.position.y -= Board.FLY_LIFT
		view.face(_track.heading(y.uid))
		view.sync(y)
		view.advance(delta)
	for i: int in range(_dying.size() - 1, -1, -1):
		var v: YokaiView = _dying[i]
		if not v.advance(delta):
			_dying.remove_at(i)
			_pool.append(v)
	var hints: bool = _tip_pads()
	# Cooldown keys are built strings: only ask while some cooldown runs, not every frame per pad.
	var cooling: bool = run.has_cooldowns()
	var cut: float = weather.range_cut()
	var selected: int = menu.selected_tower()
	for pad_id: String in _pads:
		var pv: PadView = _pads[pad_id]
		var t: Tower = run.tower_on(pad_id)
		var cool: float = 0.0
		if cooling:
			cool = run.cooldown_left("upgrade", str(t.uid)) if t != null and not t.ruined else run.cooldown_left("build", pad_id)
		pv.sync(t, cool)
		var standing: bool = t != null and not t.ruined
		if standing:
			pv.sync_ability(t.cooldown_left, float(Rules.current.tower(t.tower_id)["ability"]["cooldown"]))
		pv.show_range(standing and (cut > 0.0 or t.uid == selected), t.range_px() if standing else 0.0, cut)
		pv.show_hint(hints and t == null)
		pv.advance(delta)
	var window: float = run.combo_window()
	hud.sync(run, clampf(1.0 - _since_right / window, 0.0, 1.0), panel.is_busy())


## While a question is open, the board slides up just enough to keep its target above the sheet;
## it slides back once the sheet is down.
func _pan_board(delta: float, target_board: Vector2) -> void:
	var want: float = 0.0
	if target_board != Vector2.INF:
		var screen: Vector2 = get_viewport_rect().size
		var sheet: float = roundf(screen.y * QuestionPanel.HEIGHT_FRACTION)
		var unpanned: float = (_world.transform * target_board).y - (_world.position.y - _board_offset.y)
		want = pan_for(unpanned, screen.y - sheet, sheet)
	_pan = lerpf(_pan, want, minf(1.0, delta * PAN_SPEED))
	if absf(_pan - want) < 0.5:
		_pan = want


## How far up (negative) the board moves so a target at `target_y` on the screen sits
## PAN_CLEARANCE above a sheet whose top is at `sheet_top`; 0 when it is clear already. It never
## moves more than the sheet is high.
static func pan_for(target_y: float, sheet_top: float, sheet_height: float) -> float:
	var over: float = target_y - (sheet_top - PAN_CLEARANCE)
	if over <= 0.0:
		return 0.0
	return -minf(over, sheet_height)


func board_pan() -> float:
	return _pan


## The board's y just below the HUD's strip (and a little room): labels over yokai stay under it.
func label_floor() -> float:
	return (_world.transform.affine_inverse() * Vector2(0.0, HUD_STRIP + 8.0)).y


# --- events ---------------------------------------------------------------------------------

func _on_event(e: Dictionary) -> void:
	match str(e["type"]):
		"wave_prepare":
			var preview: Array = []
			for raw: Variant in e["preview"]:
				var p: Dictionary = (raw as Dictionary).duplicate()
				var info: ItemInfo = run.item_info(str(p.get("item", "")))
				p["gold"] = info != null and info.standing == "faded"
				preview.append(p)
			hud.show_preview(preview)
			if int(e["wave"]) == 1:
				hud.banner(tr("battle.map." + map_id), tr("hud.prepare_hint"))
			_tutorial(&"prepare", int(e["wave"]))
		"wave_start":
			hud.banner(tr("hud.wave_banner") % int(e["wave"]), "")
			sounds.play(&"sfx.wave")
			menu.close()
			_tutorial(&"wave", int(e["wave"]))
		"wave_called":
			hud.toast(tr("battle.wave_called") % int(e["bonus"]), 1.8, UiTheme.GOLD)
			_coin(int(e["bonus"]), BattleHud.wave_button_rect(get_viewport_rect().size).get_center(), true)
		"wave_rerolled":
			hud.toast(tr("battle.rerolled"), 1.8, UiTheme.GOLD)
			sounds.play(&"sfx.chime", -4.0, 1.3)
		"spawn":
			_spawned(int(e["uid"]))
		"shot":
			var t: Tower = run.find_tower(int(e["tower_uid"]))
			var target: Variant = _locate(int(e["target_uid"]))
			if t != null and target != null:
				var pv: PadView = _pads.get(t.pad_id)
				var from: Vector2 = pv.muzzle() if pv != null else t.position
				effects.shoot(str(e["projectile"]), from, int(e["target_uid"]), target)
				if pv != null:
					pv.recoil()
				if str(e["projectile"]) == "lightning":
					sounds.play(&"sfx.lightning", -8.0)
				elif str(e["projectile"]) == "arrow":
					sounds.play(&"sfx.arrow", -14.0)
		"hit":
			_hit(e)
		"shield_broken":
			_shield_broken(int(e["uid"]), int(e["layers_left"]))
		"shield_spent":
			_shield_spent(int(e["uid"]))
		"shield_regrown":
			var v: YokaiView = _views.get(int(e["uid"]))
			if v != null:
				effects.burst("frost", v.centre())
		"healed_full":
			_healed_full(int(e["uid"]))
		"cracked":
			var a: Variant = _locate(int(e["by_uid"]))
			var b: YokaiView = _views.get(int(e["uid"]))
			if b != null:
				if a != null:
					effects.thread(a, b.centre(), _link_glyph(int(e["by_uid"]), str(e["family"])))
				effects.burst("frost", b.centre())
				sounds.play(&"sfx.chime", -6.0, 1.5)
		"spirit":
			if int(e["delta"]) > 0 and _spirit_from != Vector2.INF:
				_coin(int(e["delta"]), to_screen(_spirit_from), _spirit_big)
			_spirit_from = Vector2.INF
			_spirit_big = false
		"killed":
			_killed(int(e["uid"]), int(e["spirit"]))
		"leaked":
			var v: YokaiView = _views.get(int(e["uid"]))
			if v != null:
				_retire(int(e["uid"]))
				v.leak()
			sounds.play(&"sfx.leak")
			_shake = maxf(_shake, 6.0)
		"tower_threat":
			_tower_threat(int(e["tower_uid"]), int(e["by_uid"]), float(e["seconds"]))
		"threat_cancelled":
			_threat_cancelled(int(e["tower_uid"]))
		"tower_hit":
			_tower_hit(int(e["tower_uid"]), int(e["by_uid"]))
		"tower_destroyed":
			var t: Tower = run.find_tower(int(e["tower_uid"]))
			if t != null:
				if str(e["saved_by"]) != "":
					effects.burst("heal", t.position + Vector2(0, -60))
					hud.toast(tr("battle.charm_saved"))
				else:
					effects.burst("ink", t.position + Vector2(0, -50))
					_shake = maxf(_shake, 8.0)
					sounds.play(&"sfx.tower.destroyed")
					hud.toast(tr("battle.tower_lost") % tr("tower." + t.tower_id), 2.4, UiTheme.VERMILION)
		"repaired":
			var t: Tower = run.find_tower(int(e["tower_uid"]))
			if t != null:
				effects.burst("heal", t.position + Vector2(0, -80))
				sounds.play(&"sfx.upgrade", -4.0)
		"ability":
			_ability(int(e["tower_uid"]), str(e["ability"]))
		"combo":
			if float(e["value"]) > 1.0:
				sounds.play(&"sfx.combo", -4.0, 0.9 + float(e["value"]) * 0.1)
		"built", "upgraded":
			var t: Tower = run.find_tower(int(e["tower_uid"]))
			if t != null:
				effects.burst("gold", t.position + Vector2(0, -70))
				sounds.play(&"sfx.build" if str(e["type"]) == "built" else &"sfx.upgrade")
		"healed":
			effects.burst("heal", board.shrine_position + Vector2(-20, -80))
		"charm_used":
			hud.toast(tr("battle.omiki"))
			effects.burst("heal", board.shrine_position + Vector2(-20, -80))
		"revived":
			hud.banner(tr("battle.revived"), tr("battle.revived_sub") % int(e["lives"]))
			effects.burst("heal", board.shrine_position + Vector2(-20, -80))
			effects.burst("gold", board.shrine_position + Vector2(-20, -120))
			_flash.color = Color(1.0, 0.97, 0.85, 0.7)
			sounds.play(&"sfx.ability")
		"fireworks":
			weather.fireworks(float(e["seconds"]))
			sounds.play(&"sfx.lightning", -14.0, 0.6)
		"blizzard":
			weather.blizzard(float(e["seconds"]), float(e["range_cut"]))
			hud.toast(tr("battle.blizzard") % roundi(float(e["range_cut"]) * 100.0), 2.2, UiTheme.FROST)
		"wave_cleared":
			if run.phase != &"won":
				hud.toast(tr("hud.cleared"))
		"won":
			_end(true)
		"lost":
			_end(false)


func _spawned(uid: int) -> void:
	var y: Yokai = run.find_yokai(uid)
	if y == null:
		return
	var view: YokaiView = _pool.pop_back() if not _pool.is_empty() else _new_view()
	view.setup(y)
	view.position = y.position
	_views[uid] = view
	if y.kind == &"nopperabo" and y.item != "":
		view.mark_new(tr("battle.new_word"))
		_explain_new_word(to_screen(view.centre()))
		_teach(view, uid, y.item)
	elif y.kind == &"kumo":
		var mother: Yokai = _nearest_of(&"jorogumo", y.position)
		var mv: YokaiView = _views.get(mother.uid) if mother != null else null
		if mv != null:
			effects.thread(mv.centre(), view.centre())
			effects.burst("ink", view.centre(), UiTheme.WASHI)


## The first new word of a save gets a sentence on what the label means, away from the yokai.
func _explain_new_word(at: Vector2) -> void:
	if bool(GameSettings.value("seen_new_word", false)):
		return
	hud.note(tr("battle.new_word_note"), 9.0, at)
	SaveGame.set_setting("seen_new_word", true)


## A nopperabō shows its word (DESIGN.md "Yokai": it is teaching), from the server's hint.
func _teach(view: YokaiView, uid: int, item: String) -> void:
	if not _hints.has(item):
		var reply: Dictionary = await session.hint(item)
		if reply.has("error"):
			return
		_hints[item] = "%s\n%s · %s" % [reply.get("surface", ""), reply.get("reading", ""), reply.get("meaning", "")]
	if view.uid == uid and not view.dying:
		view.teach(str(_hints[item]))


func _hit(e: Dictionary) -> void:
	var uid: int = int(e["uid"])
	var view: YokaiView = _views.get(uid)
	if view == null:
		return
	view.flash()
	var y: Yokai = run.find_yokai(uid)
	var fx: String = "hit"
	if y != null and y.has_status("slow"):
		fx = "frost"
	elif y != null and y.has_status("stun"):
		fx = "stun"
	effects.burst(fx, view.centre(), UiTheme.FROST if bool(e["shielded"]) else Color.WHITE)
	var damage: float = float(e["damage"])
	if damage >= 1.0:
		effects.number(str(roundi(damage)), view.centre() + Vector2(randf_range(-24, 24), -40),
			UiTheme.FROST if bool(e["shielded"]) else UiTheme.WASHI, 24 if bool(e["shielded"]) else 30)
	if shows_resisted(e) and y != null and run.time - float(_puffed.get(uid, -INF)) >= RESISTED_GAP:
		_puffed[uid] = run.time
		if bool(e.get("phased", false)):
			effects.passed_through(view.centre() + Vector2(0, -20), tr("battle.phased"))
		else:
			effects.resisted(view.centre() + Vector2(0, -20), resisted_type(y.kind, e.get("resisted_by", e.get("damage_type", &""))), tr("battle.resisted"))
	if bool(e["shielded"]):
		sounds.play(&"sfx.hit.shielded", -10.0)
	else:
		sounds.play(&"sfx.hit", -10.0)


## A hit shows a puff when a resistance took half of it or more, or a ghost let it pass through.
static func shows_resisted(hit: Dictionary) -> bool:
	return float(hit.get("resisted", 0.0)) >= RESISTED_SHOWN


## The damage type a hit was resisted for: what the sim says took most of it (the shooter's type, or
## area), else (an untyped hit) the kind's strongest resistance.
static func resisted_type(kind: StringName, shooter_type: Variant) -> StringName:
	if (shooter_type is StringName or shooter_type is String) and String(shooter_type) != "":
		return StringName(shooter_type)
	var r: Dictionary = Rules.current.kind(kind).get("resist", {"physical": 0.0})
	var best: StringName = &"physical"
	for k: String in r:
		if float(r[k]) > float(r[best]):
			best = StringName(k)
	return best


func _shield_broken(uid: int, layers_left: int) -> void:
	var view: YokaiView = _views.get(uid)
	if view == null:
		return
	var at: Vector2 = view.centre()
	effects.burst("shatter", at)
	effects.glyph(str(_glyphs.get(uid, "")), at)
	var y: Yokai = run.find_yokai(uid)
	if y != null and y.gold:
		effects.burst("gold", at)
	sounds.play(&"sfx.shatter")
	_spirit_from = at
	_spirit_big = true
	_hit_stop = HIT_STOP_SECONDS
	if layers_left > 0:
		effects.number(tr("battle.layer_left") % layers_left, at + Vector2(0, -90), UiTheme.FROST, 30)


## Its word has no questions left, so the layer that could never be broken fades, with no spirit.
func _shield_spent(uid: int) -> void:
	var view: YokaiView = _views.get(uid)
	if view == null:
		return
	effects.burst("frost", view.centre(), Color(UiTheme.WASHI, 0.6))
	effects.number(tr("battle.shield_spent"), view.centre() + Vector2(0, -90), UiTheme.WASHI, 26)


## A missed break heals the yokai to full: a green flash, its bar refilling, and a word for it.
func _healed_full(uid: int) -> void:
	var view: YokaiView = _views.get(uid)
	if view == null:
		return
	view.heal_full()
	effects.burst("heal", view.centre())
	effects.number(tr("battle.healed_full"), healed_at(view, label_floor()), YokaiView.HEAL_GREEN, 34)


## Where "Healed!" rises from: over the head, or beside the body when the head carries labels (a
## nopperabō teaching its word) or the HUD's strip is too close above.
static func healed_at(view: YokaiView, floor_y: float) -> Vector2:
	var over: Vector2 = view.centre() + Vector2(0, -110)
	if view.has_labels() or over.y - HEALED_RISE < floor_y:
		return Vector2(view.position.x + HEALED_SIDE, maxf(view.position.y + 10.0, floor_y + HEALED_RISE))
	return over


func _killed(uid: int, spirit: int) -> void:
	var view: YokaiView = _views.get(uid)
	if view == null:
		return
	_retire(uid)
	view.die()
	effects.burst("ink", view.centre())
	if spirit > 0:
		_spirit_from = view.centre()
	sounds.play(&"sfx.death", -4.0)


func _retire(uid: int) -> void:
	_puffed.erase(uid)
	var view: YokaiView = _views.get(uid)
	if view == null:
		return
	_views.erase(uid)
	_dying.append(view)


## A yokai is about to strike a tower: the warning over the tower and a toast naming it.
func _tower_threat(tower_uid: int, _by_uid: int, seconds: float) -> void:
	var t: Tower = run.find_tower(tower_uid)
	if t == null or t.ruined:
		return
	var pv: PadView = _pads.get(t.pad_id)
	if pv != null:
		pv.threaten(seconds)
	if _threat_toast_left <= 0.0:
		_threat_toast_left = THREAT_TOAST_GAP
		hud.toast(tr("battle.tower_threat") % tr("tower." + t.tower_id), 1.8, UiTheme.VERMILION)
		sounds.play(&"sfx.chime", -2.0, 0.7)


## The striker was stopped in time: the warning goes and the tower says it is safe.
func _threat_cancelled(tower_uid: int) -> void:
	var t: Tower = run.find_tower(tower_uid)
	var pv: PadView = _pads.get(t.pad_id) if t != null else null
	if pv == null or not pv.is_threatened():
		return
	pv.calm()
	effects.number(tr("battle.threat_cancelled"), t.position + Vector2(0, -170), UiTheme.BAMBOO, 30)


func _tower_hit(tower_uid: int, by_uid: int) -> void:
	var by: Yokai = run.find_yokai(by_uid)
	var t: Tower = run.find_tower(tower_uid)
	if t != null:
		effects.burst("hit", t.position + Vector2(0, -60), UiTheme.VERMILION)
		var pv: PadView = _pads.get(t.pad_id)
		if pv != null:
			pv.struck()
		var view: YokaiView = _views.get(by_uid)
		if view != null and by != null and by.kind == &"rokurokubi":
			view.strike(t.position)
	if by != null and by.is_boss():
		_shake = maxf(_shake, 14.0)
		sounds.play(&"sfx.stomp")
	else:
		sounds.play(&"sfx.tower.hit", -6.0)


func _ability(tower_uid: int, ability: String) -> void:
	var t: Tower = run.find_tower(tower_uid)
	var fx: String = str(ABILITY_FX.get(ability, "stun"))
	for y: Yokai in run.yokai:
		var view: YokaiView = _views.get(y.uid)
		if view != null and (ability != "bonsho_toll" or t == null or y.position.distance_to(t.position) < 260.0):
			effects.burst(fx, view.centre())
	if ability == "ama_no_iwato":
		_flash.color = Color(1.0, 0.97, 0.85, 0.85)
	elif ability != "bonsho_toll":
		_flash.color = Color(UiTheme.GOLD, 0.16)
	if t != null:
		effects.burst("gold", t.position + Vector2(0, -90))
	sounds.play(&"sfx.bell" if ability == "bonsho_toll" else &"sfx.ability")
	if ability != "bonsho_toll":
		hud.banner(tr("ability." + ability), "")


func _end(won: bool) -> void:
	if _ended:
		return
	_ended = true
	_end_left = END_DELAY
	menu.close()
	panel.cancel()
	sounds.stop_music()
	sounds.play(&"sfx.win" if won else &"sfx.lose")
	hud.banner(tr("battle.won") if won else tr("battle.lost"), "")


## What the results screen shows: the outcome and the words missed, with their answers.
func summary() -> Dictionary:
	var missed: Array = []
	for item: String in _missed:
		missed.append(_missed[item])
	return {
		"map_id": map_id, "won": run.phase == &"won", "stars": run.stars, "lives": run.lives,
		"wave": run.wave, "right": int(_answers["right"]), "wrong": int(_answers["wrong"]),
		"missed": missed, "stats": run.stats.duplicate(), "left": run.phase != &"won" and run.phase != &"lost",
	}


# --- spirit flying home ---------------------------------------------------------------------

## Spirit won: "+N 霊" pops up where it was won (big for a broken shield), then flies into the
## HUD counter, which swells when it lands.
func _coin(amount: int, from_screen: Vector2, big: bool) -> void:
	var i: int = _coin_next
	_coin_next = (_coin_next + 1) % COINS
	var c: Label = _coins[i]
	c.text = "+%d 霊" % amount
	c.add_theme_font_size_override(&"font_size", 64 if big else 40)
	c.position = from_screen - c.size / 2.0
	c.scale = Vector2.ONE * 0.6
	c.modulate = Color.WHITE
	c.visible = true
	_coin_from[i] = from_screen
	_coin_t[i] = 0.0


func _advance_coins(delta: float) -> void:
	var home: Vector2 = hud.spirit_anchor()
	for i: int in COINS:
		if _coin_t[i] < 0.0:
			continue
		_coin_t[i] += delta
		var c: Label = _coins[i]
		var t: float = _coin_t[i]
		var from: Vector2 = _coin_from[i]
		if t < COIN_RISE_SECONDS:
			var k: float = t / COIN_RISE_SECONDS
			c.position = from + Vector2(0, -60.0 * k) - c.size / 2.0
			c.scale = Vector2.ONE * (0.6 + 0.6 * sin(k * PI * 0.5))
			continue
		var k: float = minf(1.0, (t - COIN_RISE_SECONDS) / COIN_FLY_SECONDS)
		var eased: float = k * k
		var start: Vector2 = from + Vector2(0, -60.0)
		var control: Vector2 = start.lerp(home, 0.5) + Vector2(0, -120.0)
		c.position = start.lerp(control, eased).lerp(control.lerp(home, eased), eased) - c.size / 2.0
		c.scale = Vector2.ONE * lerpf(1.2, 0.45, eased)
		if k >= 1.0:
			_coin_t[i] = -1.0
			c.visible = false
			hud.pulse_spirit()
			sounds.play(&"sfx.combo", -10.0, 1.6)


func coins_flying() -> int:
	var n: int = 0
	for t: float in _coin_t:
		if t >= 0.0:
			n += 1
	return n


# --- taps -----------------------------------------------------------------------------------

func _unhandled_input(event: InputEvent) -> void:
	var mb := event as InputEventMouseButton
	if mb != null and mb.button_index == MOUSE_BUTTON_LEFT:
		get_viewport().set_input_as_handled()
		if mb.pressed:
			_press_at = mb.position
			_press_time = 0.0
			_press_long = false
		elif _press_at != Vector2.INF:
			var was_long: bool = _press_long
			var at: Vector2 = _press_at
			_press_at = Vector2.INF
			if not was_long:
				tap(board.make_canvas_position_local(at))
		return
	var motion := event as InputEventMouseMotion
	if motion != null and _press_at != Vector2.INF and motion.position.distance_to(_press_at) > LONG_PRESS_SLOP:
		_press_long = true


## A tap at a board position: a yokai breaks its shield, a pad offers towers, a tower its upgrade.
## Building, upgrading and repairing wait for Prepare; in a wave the pad says so.
func tap(at: Vector2) -> void:
	if _ended:
		return
	if menu.is_open():
		menu.close()
		return
	if panel.is_busy():
		hud.toast(tr("hud.one_question"), 1.0)
		return
	var y: Yokai = yokai_at(at)
	if y != null:
		if y.shield_layers <= 0:
			return
		ask(&"break", {"yokai_uid": y.uid}, tr("act.boss") if y.is_boss() else tr("act.break"))
		return
	var pad_id: String = pad_at(at)
	if pad_id == "":
		return
	var pv: PadView = _pads[pad_id]
	var t: Tower = run.tower_on(pad_id)
	var preparing: bool = run.phase == &"prepare"
	if t != null and not t.ruined:
		if pv.badge_contains(at):
			ask(&"cast", {"tower_uid": t.uid}, tr("act.cast") % tr("ability." + str(Rules.current.tower(t.tower_id)["ability"]["id"])))
			return
		if not preparing and t.charge < 1.0:
			pv.say_locked(tr("pad.between_waves"))
			return
		var no_question: bool = _offer(&"upgrade", {"tower_uid": t.uid}) if preparing else false
		menu.open_tower(run, loadout, t, to_screen(pv.position), run.cooldown_left("upgrade", str(t.uid)), no_question)
		return
	if not preparing:
		pv.say_locked(tr("pad.between_waves"))
		return
	menu.open_build(run, loadout, pad_id, to_screen(pv.position), _offer(&"build", {"pad_id": pad_id}))


## A long press: the info card of what is under it (a yokai, a tower, or the towers a pad offers).
func long_press(at: Vector2) -> void:
	if _ended or panel.is_busy():
		return
	var y: Yokai = yokai_at(at)
	if y != null:
		open_info(&"yokai", String(y.kind))
		return
	var pad_id: String = pad_at(at)
	if pad_id == "":
		return
	var t: Tower = run.tower_on(pad_id)
	if t != null and not t.ruined:
		if t.tier >= 3 and t.branch != "":
			open_info(&"branch", str(Rules.current.tower(t.tower_id)["branches"][t.branch]["id"]))
		else:
			open_info(&"tower", t.tower_id)


func open_info(kind: StringName, id: String) -> void:
	InfoCard.open(_cards, kind, id)


## Where info cards open (above everything else).
func info_layer() -> Control:
	return _cards


func yokai_at(at: Vector2) -> Yokai:
	var best: Yokai = null
	var best_d: float = TAP_YOKAI_RADIUS
	for y: Yokai in run.yokai:
		var view: YokaiView = _views.get(y.uid)
		if view == null:
			continue
		var radius: float = best_d * (1.5 if y.is_boss() else 1.0)
		var d: float = view.centre().distance_to(at)
		if d <= radius and (best == null or d < best_d):
			best = y
			best_d = d
	return best


func pad_at(at: Vector2) -> String:
	var best: String = ""
	var best_d: float = TAP_PAD_RADIUS
	for pad_id: String in _pads:
		var pv: PadView = _pads[pad_id]
		var d: float = minf(pv.position.distance_to(at), (pv.position + Vector2(0, -80)).distance_to(at))
		if pv.badge_contains(at):
			d = 0.0
		if d <= best_d:
			best = pad_id
			best_d = d
	return best


## Asks the question of an action, or says why it cannot be done now. With no word to spare,
## a build, upgrade, repair or cast happens at once without a question (at its higher price).
func ask(action: StringName, context: Dictionary, label: String) -> bool:
	for pad_id: String in _pads:
		(_pads[pad_id] as PadView).clear_locked()
	var req: Dictionary = actions.ask(action, context, run.asked)
	if req.has("refused"):
		var reason: String = str(req["refused"])
		if reason == "no_focus":
			hud.focus_refused()
			hud.toast(tr("battle.no_focus") % ceili(run.focus_ready_in()), 1.4, UiTheme.FROST)
		else:
			hud.toast(tr("reason." + reason))
		return false
	req["label"] = label
	_tips_done[action] = true
	hud.tip("")
	if bool(req["without_question"]):
		hud.toast(tr("battle.no_question_cast") if action == &"cast" else tr("battle.no_question_price"))
		_land(req)
		return true
	return panel.open(req)


func _on_menu_picked(action: StringName, context: Dictionary, label: String) -> void:
	menu.close()
	ask(action, context, label)


## Picks the task a menu's action will ask and prefetches its question, once per menu; true when
## there is no word to spare and the menu's actions go without a question.
func _offer(action: StringName, context: Dictionary) -> bool:
	var task: Dictionary = actions.offer(action, context, run.asked)
	if task.is_empty():
		return actions.without_question(action, context, run.asked)
	session.prefetch(str(task["item"]), str(task["skill"]), str(task["form"]))
	return false


func _on_question_requested(item: String) -> void:
	run.asked_about(item)


func _on_question_returned(item: String) -> void:
	run.unasked(item)


func _on_start_wave() -> void:
	if panel.is_busy():
		return
	menu.close()
	var reason: String = run.start_wave()
	if reason != "":
		hud.toast(tr("reason." + reason))


func _on_call_wave() -> void:
	if panel.is_busy():
		return
	var reason: String = run.call_next_wave()
	if reason != "":
		hud.toast(tr("reason." + reason))


func _on_reroll() -> void:
	if panel.is_busy():
		return
	var reason: String = run.reroll_next_wave()
	if reason != "":
		hud.toast(tr("reason." + reason))


# --- answers --------------------------------------------------------------------------------

func _on_answered(req: Dictionary, right: bool, from: Vector2, text: String, solution: Dictionary) -> void:
	actions.settle(req, right)
	var item: String = str(req["task"]["item"])
	if str(solution.get("surface", "")) != "":
		_surfaces[item] = str(solution["surface"])
	if right:
		_answers["right"] = int(_answers["right"]) + 1
		_since_right = 0.0
		sounds.play(&"sfx.taiko")
		var ctx: Dictionary = req["context"]
		if ctx.has("yokai_uid"):
			_glyphs[int(ctx["yokai_uid"])] = first_kanji(str(solution.get("surface", "")))
		_fly(text, from, req)
	else:
		_answers["wrong"] = int(_answers["wrong"]) + 1
		sounds.play(&"sfx.chime")
		_missed[item] = {"item": item, "surface": solution.get("surface", ""), "reading": solution.get("reading", ""),
			"meaning": solution.get("meaning", "")}
		_missed_here(req)


## The answer becomes the shot: the chosen text leaps off its button and arcs onto the target
## (following it as it walks), trailing fading copies of itself; the command happens when it lands.
func _fly(text: String, from: Vector2, req: Dictionary) -> void:
	var slot: int = 0
	for i: int in FLIGHTS:
		if not _flights[i].visible:
			slot = i
			break
	_flight_from[slot] = from
	_flight_req[slot] = req
	for k: int in GHOSTS + 1:
		var l: Label = _flight_label(slot, k)
		l.text = text
		l.visible = true
		l.modulate = Color(1, 1, 1, 1.0 if k == 0 else 0.35 / k)
		l.position = from - l.size / 2.0
		l.scale = Vector2.ONE
	var seconds: float = clampf(from.distance_to(to_screen(_target_of(req))) / 1000.0 * FLIGHT_SPEED, FLIGHT_MIN, FLIGHT_MAX)
	var tw := create_tween()
	tw.tween_method(_flight_step.bind(slot), 0.0, 1.0 + GHOST_LAG * GHOSTS, seconds * (1.0 + GHOST_LAG * GHOSTS))
	tw.tween_callback(_flight_done.bind(slot))


func _flight_label(slot: int, k: int) -> Label:
	return _flights[slot] if k == 0 else _ghosts[slot * GHOSTS + k - 1]


## Where the flight is at time t (0..1 the answer itself; the copies lag behind it).
func _flight_step(t: float, slot: int) -> void:
	var from: Vector2 = _flight_from[slot]
	var to: Vector2 = to_screen(_target_of(_flight_req[slot]))
	var lift: Vector2 = Vector2(0, -clampf(from.distance_to(to) * 0.35, 80.0, 320.0))
	var control: Vector2 = from.lerp(to, 0.5) + lift
	for k: int in GHOSTS + 1:
		var l: Label = _flight_label(slot, k)
		var u: float = clampf(t - GHOST_LAG * k, 0.0, 1.0)
		var eased: float = u * u * (3.0 - 2.0 * u)
		var p: Vector2 = from.lerp(control, eased).lerp(control.lerp(to, eased), eased)
		l.position = p - l.size / 2.0
		# A quick leap off the button, then smaller as it closes in, like a thrown shot.
		l.scale = Vector2.ONE * (1.0 + 0.45 * sin(minf(u * 3.0, 1.0) * PI * 0.5) - 0.35 * u) * (1.0 - 0.12 * k)
		if k == 0 and u >= 1.0 and l.visible:
			l.visible = false
			_land(_flight_req[slot])


func _flight_done(slot: int) -> void:
	for k: int in GHOSTS + 1:
		_flight_label(slot, k).visible = false


## What a miss costs, shown where it happened: the yokai shudders, heals and its word will return;
## the pad or tower rests; or the charge waits.
func _missed_here(req: Dictionary) -> void:
	var at: Vector2 = _target_of(req)
	effects.burst("ink", at, UiTheme.VERMILION)
	effects.miss(at)
	match StringName(req["action"]):
		&"break", &"boss":
			var view: YokaiView = _views.get(int(req["context"].get("yokai_uid", 0)))
			if view != null:
				view.shudder()
			hud.toast(tr("battle.missed_break_heals"), 2.2)
		&"build", &"upgrade", &"repair":
			hud.toast(tr("battle.missed_cooldown") % ceili(Rules.current.num("wrong_cooldown")))
		&"cast":
			hud.toast(tr("battle.missed_cast"))


## The kanji two linked words share, when the source word's surface is known.
func _link_glyph(source_uid: int, family: String) -> String:
	var source: Yokai = run.find_yokai(source_uid)
	if source == null or not _surfaces.has(source.item):
		return ""
	var info: ItemInfo = run.item_info(source.item)
	return shared_kanji(str(_surfaces[source.item]), info.families if info != null else PackedStringArray(), family)


## The kanji of `surface` that `family` stands for, or "" when it cannot be told. Families are one
## id per distinct kanji of the word, in the order the kanji appear (docs/ext-api.md "Traits").
static func shared_kanji(surface: String, families: PackedStringArray, family: String) -> String:
	var index: int = families.find(family)
	if index < 0:
		return ""
	var kanji := PackedStringArray()
	for ch: String in surface:
		var code: int = ch.unicode_at(0)
		if code >= 0x4E00 and code <= 0x9FFF and not kanji.has(ch):
			kanji.append(ch)
	return kanji[index] if kanji.size() == families.size() else ""


func _land(req: Dictionary) -> void:
	var reason: String = actions.apply(req)
	effects.burst("hit", _target_of(req), UiTheme.GOLD)
	effects.burst("gold", _target_of(req))
	if reason != "":
		hud.toast(tr("reason." + reason))


func _target_of(req: Dictionary) -> Vector2:
	var ctx: Dictionary = req["context"]
	if ctx.has("yokai_uid"):
		var at: Variant = _locate(int(ctx["yokai_uid"]))
		if at != null:
			return at
	if ctx.has("tower_uid"):
		var t: Tower = run.find_tower(int(ctx["tower_uid"]))
		if t != null:
			return t.position + Vector2(0, -80)
	if ctx.has("pad_id") and _pads.has(str(ctx["pad_id"])):
		return (_pads[str(ctx["pad_id"])] as PadView).position + Vector2(0, -40)
	return Board.SIZE / 2.0


func _on_panel_closed(_req: Dictionary) -> void:
	pass


func _on_question_failed(_req: Dictionary, error: Dictionary) -> void:
	hud.toast(tr("battle.question_failed") if int(error.get("error", 0)) != 429 else tr("battle.too_fast"))


func _on_leave() -> void:
	if _leave_armed > 0.0:
		_ended = true
		_end_left = 0.0
		panel.cancel()
		return
	_leave_armed = 2.5
	_leave.text = tr("battle.leave_confirm")


# --- helpers --------------------------------------------------------------------------------

func _layout_board() -> void:
	var fit: Rect2 = board_fit(get_viewport().get_visible_rect().size)
	_world.scale = fit.size
	_board_offset = fit.position
	_world.position = _board_offset + Vector2(0.0, _pan)


## Where the board goes on a screen of that size: position = offset, size = scale (both axes).
static func board_fit(screen: Vector2) -> Rect2:
	var room := Vector2(screen.x, screen.y - HUD_STRIP)
	var s: float = minf(BOARD_MAX_SCALE, minf(room.x / Board.SIZE.x, room.y / Board.SIZE.y))
	var drawn: Vector2 = Board.SIZE * s
	return Rect2(Vector2((screen.x - drawn.x) / 2.0, HUD_STRIP + (room.y - drawn.y) / 2.0), Vector2(s, s))


## A board position on the screen (where the HUD, menus and the flying answer live).
func to_screen(board_position: Vector2) -> Vector2:
	return _world.transform * board_position


func pad_view(pad_id: String) -> PadView:
	return _pads.get(pad_id)


func yokai_view(uid: int) -> YokaiView:
	return _views.get(uid)


func _locate(uid: int) -> Variant:
	var view: YokaiView = _views.get(uid)
	if view == null:
		return null
	return view.centre()


func _nearest_of(kind: StringName, at: Vector2) -> Yokai:
	var best: Yokai = null
	for y: Yokai in run.yokai:
		if y.kind == kind and (best == null or y.position.distance_to(at) < best.position.distance_to(at)):
			best = y
	return best


func _new_view() -> YokaiView:
	var v := YokaiView.new()
	v.visible = false
	board.entities.add_child(v)
	return v


## The first kanji of a word (the glyph that flies out of its shield), or the word itself.
static func first_kanji(surface: String) -> String:
	for ch: String in surface:
		var code: int = ch.unicode_at(0)
		if code >= 0x4E00 and code <= 0x9FFF:
			return ch
	return surface.left(2)


func _tip_pads() -> bool:
	return Content.map(map_id).get("tutorial_waves", 0) > 0 and run.wave == 1 and run.towers.is_empty()


## Map 1's first waves teach the moves: build, start the wave, break, upgrade (DESIGN.md "Onboarding").
func _tutorial(moment: StringName, wave: int) -> void:
	if wave > int(_map.get("tutorial_waves", 0)):
		hud.tip("")
		return
	if moment == &"prepare" and wave == 1 and not _tips_done.has(&"build"):
		hud.tip(tr("tip.build"))
	elif moment == &"wave" and wave == 1 and not _tips_done.has(&"break"):
		hud.tip(tr("tip.break"))
	elif moment == &"prepare" and wave == 2 and not _tips_done.has(&"upgrade"):
		hud.tip(tr("tip.upgrade"))
