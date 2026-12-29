class_name YokaiView extends Node2D
## One yokai on the board, pooled: a soft shadow, the walking sprite (its hurt frame on a hit, its
## death frame dissolving on a kill), one shield ring per layer centred on the kind's own shield
## anchor, the gold glow of a faded word, statuses, a health bar once it is hurt (refilling green
## when a missed break heals it), the New word label of a nopperabo, and the kinds' own moves:
## the karakasa's hops, the rokurokubi's neck strike, the nurikabe's wall. Reads a Yokai; never
## changes it.

const SMALL_SCALE: float = 1.0
const BOSS_SCALE: float = 0.85
const BAR_WIDTH: float = 76.0
## Height of the body's middle above the feet, at scale 1 (taps and effects aim here).
const CENTRE_HEIGHT: float = 52.0
const DEATH_SECONDS: float = 0.55
const LEAK_SECONDS: float = 0.25
const HURT_SECONDS: float = 0.15
const FLASH_SECONDS: float = 0.09
const SHUDDER_SECONDS: float = 0.35
## Rings drawn at most; more layers than this still count, the innermost ring stands for them.
const MAX_RINGS: int = 4
## Each ring inside the last is this much smaller (ARCHITECTURE.md "Assets", shields).
const RING_STEP: float = 0.14
const HEAL_SECONDS: float = 0.8
const STRIKE_SECONDS: float = 0.45
const HOP_HEIGHT: float = 26.0
const HEAL_GREEN := Color("#7fe08a")

var uid: int = 0
var kind: StringName = &""
var dying: bool = false

var _shadow: Sprite2D
var _body: AnimatedSprite2D
## The hurt and death frames: one still sprite on the walk's canvas and anchor.
var _still: Sprite2D
var _glow: Sprite2D
var _rings: Array[Sprite2D] = []
var _teach: Label
var _new_label: Label
var _flash: ShaderMaterial
var _dissolve: ShaderMaterial
var _hurt_texture: Texture2D
var _death_texture: Texture2D
var _shield_texture: Texture2D
var _cracked_texture: Texture2D
var _hp: float = -1.0
var _max_hp: float = 1.0
var _layers: int = -1
## The most layers seen on this yokai: ring sizes are kept from it, so a broken layer takes the
## outermost ring away and the inner ones stay as they were.
var _most_layers: int = 0
var _cracked: float = -1.0
var _held: bool = false
var _slowed: bool = false
var _hidden: bool = false
var _flash_left: float = 0.0
var _hurt_left: float = 0.0
var _death_left: float = 0.0
var _death_total: float = DEATH_SECONDS
var _spin: float = 0.0
var _shudder_left: float = 0.0
var _scale: float = SMALL_SCALE
## The shield centre's x from the feet when facing right; mirrored when the yokai faces left.
var _shield_x: float = 0.0
## Twice the shield centre's height: where the head is, which the labels stack above.
var _head_y: float = 0.0
## The highest a label may sit, in the board's coordinates: the HUD's strip covers what is above.
## The battle sets it each frame (it moves when the board slides up for a question).
var label_floor: float = -INF
var _heal_left: float = 0.0
var _heal_from: float = 1.0
var _strike_left: float = 0.0
var _strike_to: Vector2 = Vector2.ZERO
var _walk_time: float = 0.0
var _hops: bool = false
var _wall: bool = false


func _init() -> void:
	_shield_texture = Assets.texture(&"yokai.shield")
	_cracked_texture = Assets.texture(&"yokai.shield.cracked")
	_shadow = Sprite2D.new()
	_shadow.texture = PadView.SoftShadow.texture()
	add_child(_shadow)
	_glow = Sprite2D.new()
	_glow.texture = Assets.texture(&"yokai.gold")
	_glow.modulate = Color(1, 1, 1, 0.85)
	var light := CanvasItemMaterial.new()
	light.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	_glow.material = light
	add_child(_glow)
	_flash = ShaderMaterial.new()
	_flash.shader = Assets.shader(&"flash")
	_dissolve = ShaderMaterial.new()
	_dissolve.shader = Assets.shader(&"dissolve")
	_body = AnimatedSprite2D.new()
	_body.centered = false
	_body.material = _flash
	add_child(_body)
	_still = Sprite2D.new()
	_still.centered = false
	_still.visible = false
	add_child(_still)
	for i: int in MAX_RINGS:
		var ring := Sprite2D.new()
		ring.texture = _shield_texture
		ring.visible = false
		add_child(ring)
		_rings.append(ring)
	_teach = UiTheme.label("", 26, UiTheme.WASHI, 8)
	_teach.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_teach.size = Vector2(320, 76)
	_teach.visible = false
	add_child(_teach)
	_new_label = UiTheme.label("", 22, UiTheme.INK, 6)
	_new_label.add_theme_color_override(&"font_outline_color", UiTheme.GOLD)
	_new_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_new_label.size = Vector2(160, 30)
	_new_label.visible = false
	add_child(_new_label)


func setup(y: Yokai) -> void:
	uid = y.uid
	kind = y.kind
	dying = false
	visible = true
	modulate = Color.WHITE
	_flash.set_shader_parameter(&"amount", 0.0)
	var walk := StringName("yokai.%s.walk" % kind)
	_body.sprite_frames = Assets.frames(walk)
	_body.offset = -Assets.anchor(walk)
	_body.visible = true
	_body.play(&"default")
	_body.frame = y.uid % 6
	_body.speed_scale = clampf(y.speed / 60.0, 0.6, 1.8)
	_hurt_texture = Assets.texture(StringName("yokai.%s.hurt" % kind))
	_death_texture = Assets.texture(StringName("yokai.%s.death" % kind))
	_still.offset = _body.offset
	_still.visible = false
	_scale = BOSS_SCALE if y.is_boss() else SMALL_SCALE
	if y.illusion:
		_scale *= 0.85
	_body.scale = Vector2(_scale, _scale)
	_still.scale = _body.scale
	var shield: Vector3 = shield_spec(walk, _scale)
	var centre := Vector2(shield.x, shield.y)
	_shield_x = centre.x
	_glow.position = centre
	_glow.scale = Vector2(_scale, _scale) * (1.5 if y.is_boss() else 1.0)
	_glow.visible = y.gold
	var canvas: float = float(_body.sprite_frames.get_frame_texture(&"default", 0).get_width())
	_shadow.scale = Vector2(canvas / 64.0 * 0.9, canvas / 64.0 * 0.3) * _scale
	_shadow.position = Vector2(0, -2)
	var stack: float = shield.z / Assets.shield_radius(&"yokai.shield")
	for i: int in MAX_RINGS:
		var ring: Sprite2D = _rings[i]
		ring.position = centre
		ring.scale = Vector2.ONE * stack * (1.0 - RING_STEP * i)
		# Inner rings show through the outer ones a little less, so the stack reads as layers.
		ring.modulate = Color(1, 1, 1, 1.0 - 0.12 * i)
	_head_y = centre.y * 2.0
	_teach.visible = false
	_teach.position.x = -_teach.size.x / 2.0
	_new_label.visible = false
	_new_label.position.x = -_new_label.size.x / 2.0
	_place_labels()
	_hops = kind == &"karakasa"
	_wall = kind == &"nurikabe"
	_heal_left = 0.0
	_strike_left = 0.0
	_hp = -1.0
	_layers = -1
	_most_layers = 0
	_cracked = -1.0
	_death_left = 0.0
	_flash_left = 0.0
	_hurt_left = 0.0
	_shudder_left = 0.0
	_body.position = Vector2.ZERO
	_still.position = Vector2.ZERO
	sync(y)


## Shows the word of a nopperabō (it is teaching): the hint the server gave for a new word.
func teach(text: String) -> void:
	_teach.text = text
	_teach.visible = text != ""
	_place_labels()


## The New word label over a nopperabō: its word is shown to teach it.
func mark_new(text: String) -> void:
	_new_label.text = text
	_new_label.visible = text != ""
	_place_labels()


func new_label() -> String:
	return _new_label.text if _new_label.visible else ""


func has_labels() -> bool:
	return _teach.visible or _new_label.visible


## The top of the labels over the head in the board's coordinates; the head's when none shows.
func labels_top() -> float:
	if _new_label.visible:
		return position.y + _new_label.position.y
	if _teach.visible:
		return position.y + _teach.position.y
	return position.y + _head_y


## The New word label sits over the word being taught, the pair over the head; on a path along
## the top edge the pair moves down just enough to stay below the HUD's strip.
func _place_labels() -> void:
	var teach_y: float = _head_y - 92.0
	var new_y: float = teach_y - 32.0 if _teach.visible else _head_y - 40.0
	var top: float = new_y if _new_label.visible else teach_y
	var shift: float = maxf(0.0, label_floor - position.y - top) if has_labels() else 0.0
	_teach.position.y = teach_y + shift
	_new_label.position.y = new_y + shift


## Where the shield stack sits and how big it is, from the kind's walk entry in the manifest
## (`Assets.shield_center` and `Assets.shield_radius`, fitted to each silhouette).
## → Vector3(centre x, centre y relative to the feet, outer radius), at the view's scale.
static func shield_spec(walk: StringName, view_scale: float) -> Vector3:
	var at: Vector2 = (Assets.shield_center(walk) - Assets.anchor(walk)) * view_scale
	return Vector3(at.x, at.y, Assets.shield_radius(walk) * view_scale)


## A missed break: the yokai heals to full, its bar refilling green.
func heal_full() -> void:
	if dying:
		return
	_heal_from = clampf(_hp / maxf(_max_hp, 0.01), 0.0, 1.0)
	_heal_left = HEAL_SECONDS
	queue_redraw()


func is_healing() -> bool:
	return _heal_left > 0.0


## A rokurokubi strikes a tower from range: its neck stretches out to it and back.
func strike(target: Vector2) -> void:
	_strike_to = target - position
	_strike_left = STRIKE_SECONDS


func centre() -> Vector2:
	return position + _rings[0].position


## Shield rings drawn now (one per layer, at most MAX_RINGS).
func rings_shown() -> int:
	var n: int = 0
	for ring: Sprite2D in _rings:
		if ring.visible:
			n += 1
	return n


func sync(y: Yokai) -> void:
	if y.shield_layers != _layers or y.cracked != _cracked:
		_layers = y.shield_layers
		_cracked = y.cracked
		_show_rings()
	if y.hp != _hp or y.max_hp != _max_hp:
		_hp = y.hp
		_max_hp = y.max_hp
		queue_redraw()
	var held: bool = y.held()
	var slowed: bool = y.has_status("slow")
	if held != _held or slowed != _slowed or y.hidden != _hidden:
		_held = held
		_slowed = slowed
		_hidden = y.hidden
		_body.speed_scale = 0.0 if held else clampf(y.speed / 60.0, 0.6, 1.8) * (0.5 if slowed else 1.0)
		var tint := Color.WHITE
		if slowed:
			tint = UiTheme.FROST.lerp(Color.WHITE, 0.35)
		if _hidden:
			tint.a = 0.5
		_body.modulate = tint
		_still.modulate = tint
		queue_redraw()


## One ring per layer; only the outermost one shows the crack.
func _show_rings() -> void:
	_most_layers = clampi(maxi(_most_layers, _layers), 0, MAX_RINGS)
	var outer: int = _most_layers - mini(_layers, _most_layers)
	for i: int in MAX_RINGS:
		var ring: Sprite2D = _rings[i]
		ring.visible = i >= outer and i < _most_layers
		if ring.visible:
			ring.texture = _cracked_texture if i == outer and _cracked > 0.0 else _shield_texture


func face(heading: int) -> void:
	if heading != 0:
		_body.flip_h = heading < 0
		_still.flip_h = _body.flip_h
		_place_shield(0.0)


## The shield's centre is mirrored with the body; dx is a shudder's sideways shake.
func _place_shield(dx: float) -> void:
	var x: float = (-_shield_x if _body.flip_h else _shield_x) + dx
	_glow.position.x = x
	for ring: Sprite2D in _rings:
		ring.position.x = x


## A hit: the hurt frame for a moment, flashed white.
func flash() -> void:
	if dying:
		return
	_flash_left = FLASH_SECONDS
	_hurt_left = HURT_SECONDS
	_flash.set_shader_parameter(&"amount", 1.0)
	_still.texture = _hurt_texture
	_still.material = _flash
	_still.visible = true
	_body.visible = false


## A wrong answer about this yokai: it shakes its shield off the blow.
func shudder() -> void:
	_shudder_left = SHUDDER_SECONDS


func die() -> void:
	dying = true
	_death_left = DEATH_SECONDS
	_death_total = DEATH_SECONDS
	_hurt_left = 0.0
	_still.texture = _death_texture
	_still.material = _dissolve
	_dissolve.set_shader_parameter(&"progress", 0.0)
	_still.visible = true
	_body.visible = false
	_body.stop()
	for ring: Sprite2D in _rings:
		ring.visible = false
	_glow.visible = false
	_teach.visible = false
	_new_label.visible = false
	_heal_left = 0.0
	modulate = Color.WHITE
	_hp = _max_hp
	queue_redraw()


func leak() -> void:
	dying = true
	_death_left = LEAK_SECONDS
	_death_total = LEAK_SECONDS
	_teach.visible = false
	_new_label.visible = false


## Animates flashes, the hurt frame and death; false once a dying view is done and may go back to
## the pool.
func advance(delta: float) -> bool:
	if _flash_left > 0.0:
		_flash_left -= delta
		_flash.set_shader_parameter(&"amount", maxf(0.0, _flash_left / FLASH_SECONDS))
	if _hurt_left > 0.0:
		_hurt_left -= delta
		if _hurt_left <= 0.0 and not dying:
			_still.visible = false
			_body.visible = true
	if _shudder_left > 0.0:
		_shudder_left = maxf(0.0, _shudder_left - delta)
		var dx: float = sin(_shudder_left * 70.0) * 8.0 * (_shudder_left / SHUDDER_SECONDS)
		_body.position.x = dx
		_still.position.x = dx
		_place_shield(dx)
	if has_labels():
		_place_labels()
	if _held and not dying:
		_spin += delta * 5.0
		queue_redraw()
	if _heal_left > 0.0:
		_heal_left = maxf(0.0, _heal_left - delta)
		modulate = Color.WHITE.lerp(Color(0.7, 1.6, 0.75), _heal_left / HEAL_SECONDS)
		queue_redraw()
	if _strike_left > 0.0:
		_strike_left = maxf(0.0, _strike_left - delta)
		queue_redraw()
	if _hops and not dying and not _held:
		_walk_time += delta * _body.speed_scale
		var hop: float = -absf(sin(_walk_time * 3.2)) * HOP_HEIGHT
		_body.position.y = hop
		_still.position.y = hop
	if dying:
		_death_left -= delta
		if _still.material == _dissolve and _still.visible:
			_dissolve.set_shader_parameter(&"progress", 1.0 - maxf(0.0, _death_left) / _death_total)
		else:
			modulate.a = maxf(0.0, _death_left / _death_total)
		if _death_left <= 0.0:
			visible = false
			return false
	return true


func _draw() -> void:
	if dying:
		return
	var top: float = _rings[0].position.y * 2.0 - 8.0
	if _wall:
		# The wall holds the path: a dark band across it that the yokai behind cannot pass.
		draw_rect(Rect2(Vector2(30, -96) * _scale, Vector2(12, 100) * _scale), Color(UiTheme.INK, 0.4))
	if _strike_left > 0.0:
		var t: float = 1.0 - absf(1.0 - 2.0 * (1.0 - _strike_left / STRIKE_SECONDS))
		var neck_from: Vector2 = _rings[0].position
		var head: Vector2 = neck_from.lerp(_strike_to + Vector2(0, -90), t)
		draw_line(neck_from, head, UiTheme.WASHI.darkened(0.2), 12.0)
		draw_line(neck_from, head, UiTheme.SAKURA, 6.0)
		draw_circle(head, 18.0, UiTheme.WASHI)
		draw_circle(head + Vector2(5, -3), 3.0, UiTheme.INK)
	if _held:
		for i: int in 3:
			var a: float = _spin + TAU * i / 3.0
			draw_circle(Vector2(cos(a) * 30.0, top - 4.0 + sin(a) * 8.0), 6.0, UiTheme.GOLD)
	if (_hp < _max_hp and _hp > 0.0) or _heal_left > 0.0:
		var w: float = BAR_WIDTH * (_scale / SMALL_SCALE)
		var r := Rect2(-w / 2.0, top, w, 9.0)
		draw_rect(r.grow(3.0), UiTheme.INK)
		draw_rect(r, UiTheme.INDIGO)
		var frac: float = clampf(_hp / _max_hp, 0.0, 1.0)
		if _heal_left > 0.0:
			var k: float = 1.0 - _heal_left / HEAL_SECONDS
			frac = lerpf(_heal_from, 1.0, minf(1.0, k * 2.0))
			draw_rect(r.grow(7.0), Color(HEAL_GREEN, 0.5 * (1.0 - k)))
			draw_rect(Rect2(r.position, Vector2(w * frac, r.size.y)), HEAL_GREEN)
		else:
			draw_rect(Rect2(r.position, Vector2(w * frac, r.size.y)), UiTheme.VERMILION if frac < 0.35 else UiTheme.BAMBOO)
