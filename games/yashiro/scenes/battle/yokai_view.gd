class_name YokaiView extends Node2D
## One yokai on the board, pooled: the walking sprite (its hurt frame on a hit, its death frame
## dissolving on a kill), one shield ring per layer, the gold glow of a faded word, statuses, and
## a health bar once it is hurt. Reads a Yokai; never changes it.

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

var uid: int = 0
var kind: StringName = &""
var dying: bool = false

var _body: AnimatedSprite2D
## The hurt and death frames: one still sprite on the walk's canvas and anchor.
var _still: Sprite2D
var _glow: Sprite2D
var _rings: Array[Sprite2D] = []
var _teach: Label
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


func _init() -> void:
	_shield_texture = Assets.texture(&"yokai.shield")
	_cracked_texture = Assets.texture(&"yokai.shield.cracked")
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
	var centre := Vector2(0, -CENTRE_HEIGHT * _scale * (1.9 if y.is_boss() else 1.0))
	_glow.position = centre
	_glow.scale = Vector2(_scale, _scale) * (1.5 if y.is_boss() else 1.0)
	_glow.visible = y.gold
	var stack: float = _scale * (1.6 if y.is_boss() else 1.0) * 1.15
	for i: int in MAX_RINGS:
		var ring: Sprite2D = _rings[i]
		ring.position = centre
		ring.scale = Vector2.ONE * stack * (1.0 - RING_STEP * i)
		# Inner rings show through the outer ones a little less, so the stack reads as layers.
		ring.modulate = Color(1, 1, 1, 1.0 - 0.12 * i)
	_teach.visible = false
	_teach.position = Vector2(-_teach.size.x / 2.0, centre.y * 2.0 - 92)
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
	_hp = _max_hp
	queue_redraw()


func leak() -> void:
	dying = true
	_death_left = LEAK_SECONDS
	_death_total = LEAK_SECONDS
	_teach.visible = false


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
		for ring: Sprite2D in _rings:
			ring.position.x = dx
	if _held and not dying:
		_spin += delta * 5.0
		queue_redraw()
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
	if _held:
		for i: int in 3:
			var a: float = _spin + TAU * i / 3.0
			draw_circle(Vector2(cos(a) * 30.0, top - 4.0 + sin(a) * 8.0), 6.0, UiTheme.GOLD)
	if _hp < _max_hp and _hp > 0.0:
		var w: float = BAR_WIDTH * (_scale / SMALL_SCALE)
		var r := Rect2(-w / 2.0, top, w, 9.0)
		draw_rect(r.grow(3.0), UiTheme.INK)
		draw_rect(r, UiTheme.INDIGO)
		var frac: float = clampf(_hp / _max_hp, 0.0, 1.0)
		draw_rect(Rect2(r.position, Vector2(w * frac, r.size.y)), UiTheme.VERMILION if frac < 0.35 else UiTheme.BAMBOO)
