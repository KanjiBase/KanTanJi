class_name YokaiView extends Node2D
## One yokai on the board, pooled: the walking sprite, its shield layers, the gold glow of a faded
## word, statuses, and a health bar once it is hurt. Reads a Yokai; never changes it.

const SMALL_SCALE: float = 1.0
const BOSS_SCALE: float = 0.85
const BAR_WIDTH: float = 76.0
## Height of the body's middle above the feet, at scale 1 (taps and effects aim here).
const CENTRE_HEIGHT: float = 52.0
const DEATH_SECONDS: float = 0.55

var uid: int = 0
var kind: StringName = &""
var dying: bool = false

var _body: AnimatedSprite2D
var _glow: Sprite2D
var _shield: Sprite2D
var _shield_outer: Sprite2D
var _teach: Label
var _flash: ShaderMaterial
var _dissolve: ShaderMaterial
var _hp: float = -1.0
var _max_hp: float = 1.0
var _layers: int = -1
var _cracked: float = -1.0
var _held: bool = false
var _slowed: bool = false
var _hidden: bool = false
var _flash_left: float = 0.0
var _death_left: float = 0.0
var _spin: float = 0.0
var _scale: float = SMALL_SCALE


func _init() -> void:
	_glow = Sprite2D.new()
	_glow.texture = Assets.texture(&"yokai.gold")
	_glow.modulate = Color(1, 1, 1, 0.85)
	add_child(_glow)
	_body = AnimatedSprite2D.new()
	_body.centered = false
	_flash = ShaderMaterial.new()
	_flash.shader = Assets.shader(&"flash")
	_dissolve = ShaderMaterial.new()
	_dissolve.shader = Assets.shader(&"dissolve")
	_body.material = _flash
	add_child(_body)
	_shield_outer = Sprite2D.new()
	_shield_outer.texture = Assets.texture(&"yokai.shield")
	_shield_outer.modulate = Color(1, 1, 1, 0.55)
	add_child(_shield_outer)
	_shield = Sprite2D.new()
	add_child(_shield)
	_teach = UiTheme.label("", 22, UiTheme.WASHI, 6)
	_teach.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_teach.size = Vector2(260, 64)
	_teach.visible = false
	add_child(_teach)


func setup(y: Yokai) -> void:
	uid = y.uid
	kind = y.kind
	dying = false
	visible = true
	modulate = Color.WHITE
	_body.material = _flash
	_flash.set_shader_parameter(&"amount", 0.0)
	var id := StringName("yokai.%s.walk" % kind)
	_body.sprite_frames = Assets.frames(id)
	_body.offset = -Assets.anchor(id)
	_body.play(&"default")
	_body.frame = y.uid % 6
	_body.speed_scale = clampf(y.speed / 60.0, 0.6, 1.8)
	_scale = BOSS_SCALE if y.is_boss() else SMALL_SCALE
	if y.illusion:
		_scale *= 0.85
	_body.scale = Vector2(_scale, _scale)
	var centre := Vector2(0, -CENTRE_HEIGHT * _scale * (1.9 if y.is_boss() else 1.0))
	_glow.position = centre
	_glow.scale = Vector2(_scale, _scale) * (1.5 if y.is_boss() else 1.0)
	_glow.visible = y.gold
	_shield.position = centre
	_shield_outer.position = centre
	var shield_size: float = _scale * (1.75 if y.is_boss() else 1.05)
	_shield.scale = Vector2(shield_size, shield_size)
	_shield_outer.scale = _shield.scale * 1.18
	_teach.visible = false
	_teach.position = Vector2(-130, centre.y * 2.0 - 70)
	_hp = -1.0
	_layers = -1
	_cracked = -1.0
	_death_left = 0.0
	_flash_left = 0.0
	sync(y)


## Shows the word of a nopperabō (it is teaching): the hint the server gave for a new word.
func teach(text: String) -> void:
	_teach.text = text
	_teach.visible = text != ""


func centre() -> Vector2:
	return position + _shield.position


func sync(y: Yokai) -> void:
	if y.shield_layers != _layers or y.cracked != _cracked:
		_layers = y.shield_layers
		_cracked = y.cracked
		_shield.visible = _layers > 0
		_shield_outer.visible = _layers > 1
		_shield.texture = Assets.texture(&"yokai.shield.cracked" if _cracked > 0.0 else &"yokai.shield")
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
		queue_redraw()


func face(heading: int) -> void:
	if heading != 0:
		_body.flip_h = heading < 0


func flash() -> void:
	_flash_left = 0.09
	_flash.set_shader_parameter(&"amount", 1.0)


func die() -> void:
	dying = true
	_death_left = DEATH_SECONDS
	_body.material = _dissolve
	_dissolve.set_shader_parameter(&"progress", 0.0)
	_body.speed_scale = 0.0
	_shield.visible = false
	_shield_outer.visible = false
	_glow.visible = false
	_teach.visible = false
	_hp = _max_hp
	queue_redraw()


func leak() -> void:
	dying = true
	_death_left = 0.25
	_teach.visible = false


## Animates flashes and death; false once a dying view is done and may go back to the pool.
func advance(delta: float) -> bool:
	if _flash_left > 0.0:
		_flash_left -= delta
		_flash.set_shader_parameter(&"amount", maxf(0.0, _flash_left / 0.09))
	if _held and not dying:
		_spin += delta * 5.0
		queue_redraw()
	if dying:
		_death_left -= delta
		if _body.material == _dissolve:
			_dissolve.set_shader_parameter(&"progress", 1.0 - maxf(0.0, _death_left) / DEATH_SECONDS)
		else:
			modulate.a = maxf(0.0, _death_left / 0.25)
		if _death_left <= 0.0:
			visible = false
			return false
	return true


func _draw() -> void:
	if dying:
		return
	var top: float = _shield.position.y * 2.0 - 8.0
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
