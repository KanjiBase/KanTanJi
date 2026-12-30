class_name BattleEffects extends Node2D
## Everything that flies or bursts on the board, all pooled so a busy wave allocates nothing:
## projectiles from `shot` events, particle bursts, the kanji glyph of a shattered shield,
## floating numbers, kanji-link threads, lightning, and the "resisted" puff that teaches which
## damage type a yokai shrugs off.

const PROJECTILES: int = 48
const LABELS: int = 24
const LINES: int = 12
const BURSTS_PER_KIND: int = 6
const PARTICLE_KINDS: PackedStringArray = ["hit", "shatter", "ink", "lightning", "frost", "fire", "stun", "heal", "gold"]
const FLIGHT_SECONDS: Dictionary = {"arrow": 0.16, "talisman": 0.3, "bell": 0.34, "light": 0.2, "lightning": 0.08}
const THREAD_SECONDS: float = 1.1
const MISS_SECONDS: float = 0.7
const MISS_DIRS: Array[Vector2] = [Vector2(1, 1), Vector2(1, -1)]
const PUFFS: int = 6
const PUFF_SECONDS: float = 0.9
## Drawn when the damage-type icons are not in the manifest yet.
const DAMAGE_GLYPH: Dictionary = {&"physical": "物", &"spirit": "霊", &"area": "範"}

## Where a yokai is drawn now (uid → board position), or null when gone. Set by the battle.
var locate: Callable

var _shots: Array[Sprite2D] = []
var _shot_from: PackedVector2Array = PackedVector2Array()
var _shot_to: PackedVector2Array = PackedVector2Array()
var _shot_target: PackedInt32Array = PackedInt32Array()
var _shot_t: PackedFloat32Array = PackedFloat32Array()
var _shot_len: PackedFloat32Array = PackedFloat32Array()
var _shot_arc: PackedFloat32Array = PackedFloat32Array()
var _shot_spin: PackedFloat32Array = PackedFloat32Array()
var _shot_next: int = 0
var _labels: Array[Label] = []
var _label_t: PackedFloat32Array = PackedFloat32Array()
var _label_vy: PackedFloat32Array = PackedFloat32Array()
var _label_life: PackedFloat32Array = PackedFloat32Array()
var _label_next: int = 0
var _lines: Array[Line2D] = []
var _line_t: PackedFloat32Array = PackedFloat32Array()
var _line_life: PackedFloat32Array = PackedFloat32Array()
var _line_next: int = 0
var _bursts: Dictionary = {}
var _burst_next: Dictionary = {}
var _textures: Dictionary = {}
var _mark_on: bool = false
var _mark_at: Vector2 = Vector2.ZERO
var _mark_time: float = 0.0
var _miss_at: Vector2 = Vector2.ZERO
var _miss_left: float = 0.0
var _puffs: Array[Sprite2D] = []
var _puff_icons: Array[Sprite2D] = []
var _puff_t: PackedFloat32Array = PackedFloat32Array()
var _puff_next: int = 0
var _puff_text: PackedStringArray = PackedStringArray()
var _damage_icons: Dictionary = {}


func _ready() -> void:
	for id: String in ["arrow", "talisman", "bell", "light"]:
		_textures[id] = Assets.texture(StringName("projectile." + id))
	for i: int in PROJECTILES:
		var s := Sprite2D.new()
		s.visible = false
		s.scale = Vector2(0.8, 0.8)
		add_child(s)
		_shots.append(s)
	_shot_from.resize(PROJECTILES)
	_shot_to.resize(PROJECTILES)
	_shot_target.resize(PROJECTILES)
	_shot_t.resize(PROJECTILES)
	_shot_len.resize(PROJECTILES)
	_shot_arc.resize(PROJECTILES)
	_shot_spin.resize(PROJECTILES)
	_shot_t.fill(-1.0)
	for kind: String in PARTICLE_KINDS:
		var list: Array[Node2D] = []
		var packed: PackedScene = Assets.scene(StringName("particles." + kind))
		for i: int in BURSTS_PER_KIND:
			var fx := packed.instantiate() as Node2D
			add_child(fx)
			_quiet(fx)
			list.append(fx)
		_bursts[kind] = list
		_burst_next[kind] = 0
	for i: int in LINES:
		var line := Line2D.new()
		line.visible = false
		line.width = 7.0
		line.joint_mode = Line2D.LINE_JOINT_ROUND
		line.begin_cap_mode = Line2D.LINE_CAP_ROUND
		line.end_cap_mode = Line2D.LINE_CAP_ROUND
		var mat := CanvasItemMaterial.new()
		mat.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
		line.material = mat
		line.points = PackedVector2Array([Vector2.ZERO, Vector2.ZERO, Vector2.ZERO, Vector2.ZERO, Vector2.ZERO, Vector2.ZERO])
		add_child(line)
		_lines.append(line)
	_line_t.resize(LINES)
	_line_life.resize(LINES)
	_line_t.fill(-1.0)
	for i: int in LABELS:
		var l := UiTheme.label("", 30, UiTheme.WASHI, 8)
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		l.size = Vector2(240, 120)
		l.pivot_offset = l.size / 2.0
		l.visible = false
		add_child(l)
		_labels.append(l)
	_label_t.resize(LABELS)
	_label_vy.resize(LABELS)
	_label_life.resize(LABELS)
	_label_t.fill(-1.0)
	for i: int in PUFFS:
		var s := Sprite2D.new()
		s.visible = false
		s.texture = Assets.texture(&"fx.smoke")
		add_child(s)
		_puffs.append(s)
		var icon := Sprite2D.new()
		icon.visible = false
		icon.scale = Vector2(0.5, 0.5)
		add_child(icon)
		_puff_icons.append(icon)
	_puff_t.resize(PUFFS)
	_puff_t.fill(-1.0)
	_puff_text.resize(PUFFS)
	for t: StringName in DAMAGE_GLYPH:
		var id := StringName("ui.damage." + String(t))
		_damage_icons[t] = Assets.texture(id)


## A shot from a tower that homes on its target's drawn position.
func shoot(projectile: String, from: Vector2, target_uid: int, to: Vector2) -> void:
	if projectile == "lightning":
		bolt(from, to)
		return
	var i: int = _shot_next
	_shot_next = (_shot_next + 1) % PROJECTILES
	var s: Sprite2D = _shots[i]
	s.texture = _textures.get(projectile, _textures["arrow"])
	s.position = from
	s.visible = true
	s.modulate = Color.WHITE
	_shot_from[i] = from
	_shot_to[i] = to
	_shot_target[i] = target_uid
	_shot_t[i] = 0.0
	_shot_len[i] = float(FLIGHT_SECONDS.get(projectile, 0.2))
	_shot_arc[i] = 60.0 if projectile == "bell" else (20.0 if projectile == "talisman" else 0.0)
	_shot_spin[i] = 12.0 if projectile == "talisman" else 0.0


func burst(kind: String, at: Vector2, tint: Color = Color.WHITE) -> void:
	var list: Array = _bursts.get(kind, [])
	if list.is_empty():
		return
	var n: int = int(_burst_next[kind])
	_burst_next[kind] = (n + 1) % list.size()
	var fx: Node2D = list[n]
	fx.position = at
	fx.modulate = tint
	for child: Node in fx.get_children():
		if child is CPUParticles2D:
			(child as CPUParticles2D).restart()


## The kanji of a broken shield flies out of the burst.
func glyph(text: String, at: Vector2) -> void:
	var l: Label = _take_label(text, at + Vector2(0, -80), 1.0, -150.0)
	l.add_theme_font_override(&"font", Assets.font(&"brush"))
	l.add_theme_font_size_override(&"font_size", 120)
	l.add_theme_color_override(&"font_color", UiTheme.INK)
	l.add_theme_color_override(&"font_outline_color", UiTheme.WASHI)
	l.scale = Vector2(0.6, 0.6)


func number(text: String, at: Vector2, color: Color, size: int = 30) -> void:
	var l: Label = _take_label(text, at, 0.75, -70.0)
	l.remove_theme_font_override(&"font")
	l.add_theme_font_size_override(&"font_size", size)
	l.add_theme_color_override(&"font_color", color)
	l.add_theme_color_override(&"font_outline_color", UiTheme.INK)
	l.scale = Vector2.ONE


## The glowing thread of a kanji link between two yokai, with the kanji they share flashing at
## its top (when it is known).
func thread(from: Vector2, to: Vector2, glyph_text: String = "") -> void:
	var line: Line2D = _take_line(THREAD_SECONDS)
	line.default_color = UiTheme.GOLD
	line.width = 8.0
	var lift: float = clampf(from.distance_to(to) * 0.25, 40.0, 140.0)
	for k: int in 6:
		var t: float = k / 5.0
		line.set_point_position(k, from.lerp(to, t) + Vector2(0, -sin(t * PI) * lift))
	if glyph_text != "":
		var l: Label = _take_label(glyph_text, from.lerp(to, 0.5) + Vector2(0, -lift - 30.0), THREAD_SECONDS, -30.0)
		l.add_theme_font_override(&"font", Assets.font(&"brush"))
		l.add_theme_font_size_override(&"font_size", 84)
		l.add_theme_color_override(&"font_color", UiTheme.GOLD)
		l.add_theme_color_override(&"font_outline_color", UiTheme.INK)
		l.scale = Vector2(0.5, 0.5)


func bolt(from: Vector2, to: Vector2) -> void:
	var line: Line2D = _take_line(0.14)
	line.default_color = UiTheme.FROST.lerp(Color.WHITE, 0.4)
	line.width = 5.0
	var normal: Vector2 = (to - from).orthogonal().normalized()
	for k: int in 6:
		var t: float = k / 5.0
		var jag: float = 0.0 if k == 0 or k == 5 else randf_range(-22.0, 22.0)
		line.set_point_position(k, from.lerp(to, t) + normal * jag)
	burst("lightning", to)


## Most of a hit was shrugged off: a grey puff, the damage type's icon and "resisted".
func resisted(at: Vector2, damage_type: StringName, text: String) -> void:
	var icon: Variant = _damage_icons.get(damage_type)
	var glyph: String = "" if icon != null else str(DAMAGE_GLYPH.get(damage_type, ""))
	_puff(at, (glyph + " " + text).strip_edges(), icon, Color(0.8, 0.8, 0.85, 0.85), Color(0.88, 0.89, 0.93))


## A shot went through a ghost: a pale puff and "passes through", with no damage type, since no
## type would have helped.
func passed_through(at: Vector2, text: String) -> void:
	_puff(at, text, null, Color(0.75, 0.9, 1.0, 0.6), Color(0.8, 0.93, 1.0))


func _puff(at: Vector2, text: String, icon: Variant, tint: Color, text_color: Color) -> void:
	var i: int = _puff_next
	_puff_next = (_puff_next + 1) % PUFFS
	var s: Sprite2D = _puffs[i]
	s.position = at
	s.visible = true
	s.modulate = tint
	s.scale = Vector2(0.6, 0.6)
	_puff_t[i] = 0.0
	var l: Label = _take_label(text, at + Vector2(0, -56), PUFF_SECONDS, -40.0)
	l.remove_theme_font_override(&"font")
	l.add_theme_font_size_override(&"font_size", 30)
	l.add_theme_color_override(&"font_color", text_color)
	l.add_theme_constant_override(&"outline_size", 10)
	l.add_theme_color_override(&"font_outline_color", UiTheme.INK)
	l.scale = Vector2.ONE
	_puff_text[i] = text
	var badge: Sprite2D = _puff_icons[i]
	badge.visible = icon != null
	if icon != null:
		badge.texture = icon
		badge.position = at + Vector2(-70, -56)
		badge.modulate = Color.WHITE


## The words of the puffs on screen, newest last.
func puff_texts() -> PackedStringArray:
	var out := PackedStringArray()
	for k: int in PUFFS:
		var i: int = (_puff_next + k) % PUFFS
		if _puff_t[i] >= 0.0:
			out.append(_puff_text[i])
	return out


func puffs_shown() -> int:
	var n: int = 0
	for t: float in _puff_t:
		if t >= 0.0:
			n += 1
	return n


## A brush-red cross over what a wrong answer was about, drawn for MISS_SECONDS.
func miss(at: Vector2) -> void:
	_miss_at = at
	_miss_left = MISS_SECONDS
	queue_redraw()


## A pulsing ring on what the open question is about, so the player sees the target under the panel.
func mark(on: bool, at: Vector2 = Vector2.ZERO) -> void:
	if on or _mark_on:
		queue_redraw()
	_mark_on = on
	_mark_at = at


func _draw() -> void:
	if _miss_left > 0.0:
		var k: float = _miss_left / MISS_SECONDS
		var r: float = 34.0 + 22.0 * (1.0 - k)
		var c := Color(UiTheme.VERMILION, minf(1.0, k * 2.0))
		var ink := Color(UiTheme.INK, c.a)
		for d: Vector2 in MISS_DIRS:
			draw_line(_miss_at - d * r, _miss_at + d * r, ink, 18.0)
			draw_line(_miss_at - d * r, _miss_at + d * r, c, 11.0)
	if not _mark_on:
		return
	var r: float = 70.0 + 6.0 * sin(_mark_time * 8.0)
	draw_arc(_mark_at, r + 4.0, 0.0, TAU, 48, Color(UiTheme.INK, 0.5), 10.0)
	draw_arc(_mark_at, r, 0.0, TAU, 48, UiTheme.GOLD, 6.0)
	for k: int in 4:
		var a: float = _mark_time * 2.0 + TAU * k / 4.0
		draw_line(_mark_at + Vector2(cos(a), sin(a)) * (r + 8.0), _mark_at + Vector2(cos(a), sin(a)) * (r + 26.0), UiTheme.VERMILION, 6.0)


func _process(delta: float) -> void:
	_mark_time += delta
	if _miss_left > 0.0:
		_miss_left = maxf(0.0, _miss_left - delta)
		queue_redraw()
	for i: int in PROJECTILES:
		if _shot_t[i] < 0.0:
			continue
		_shot_t[i] += delta
		var target: Variant = locate.call(_shot_target[i]) if locate.is_valid() else null
		if target != null:
			_shot_to[i] = target
		var k: float = minf(1.0, _shot_t[i] / _shot_len[i])
		var s: Sprite2D = _shots[i]
		var p: Vector2 = _shot_from[i].lerp(_shot_to[i], k) + Vector2(0, -sin(k * PI) * _shot_arc[i])
		if _shot_spin[i] > 0.0:
			s.rotation += _shot_spin[i] * delta
		else:
			s.rotation = (p - s.position).angle() if p != s.position else s.rotation
		s.position = p
		if k >= 1.0:
			_shot_t[i] = -1.0
			s.visible = false
	for i: int in LABELS:
		if _label_t[i] < 0.0:
			continue
		_label_t[i] += delta
		var l: Label = _labels[i]
		l.position.y += _label_vy[i] * delta
		var life: float = _label_life[i]
		var t: float = _label_t[i] / life
		if l.scale.x < 1.2 and t < 0.3:
			l.scale = Vector2.ONE * minf(1.25, l.scale.x + delta * 3.0)
		l.modulate.a = 1.0 if t < 0.55 else maxf(0.0, 1.0 - (t - 0.55) / 0.45)
		if t >= 1.0:
			_label_t[i] = -1.0
			l.visible = false
	for i: int in PUFFS:
		if _puff_t[i] < 0.0:
			continue
		_puff_t[i] += delta
		var p: Sprite2D = _puffs[i]
		var k: float = _puff_t[i] / PUFF_SECONDS
		p.scale = Vector2.ONE * (0.6 + 0.5 * k)
		p.modulate.a = maxf(0.0, 0.85 * (1.0 - k))
		_puff_icons[i].modulate.a = p.modulate.a
		if k >= 1.0:
			_puff_t[i] = -1.0
			p.visible = false
			_puff_icons[i].visible = false
	for i: int in LINES:
		if _line_t[i] < 0.0:
			continue
		_line_t[i] += delta
		var line: Line2D = _lines[i]
		line.modulate.a = maxf(0.0, 1.0 - _line_t[i] / _line_life[i])
		if _line_t[i] >= _line_life[i]:
			_line_t[i] = -1.0
			line.visible = false


func _take_label(text: String, at: Vector2, life: float, rise: float) -> Label:
	var i: int = _label_next
	_label_next = (_label_next + 1) % LABELS
	var l: Label = _labels[i]
	l.remove_theme_constant_override(&"outline_size")
	l.text = text
	l.position = at - l.size / 2.0
	l.modulate = Color.WHITE
	l.visible = true
	_label_t[i] = 0.0
	_label_vy[i] = rise
	_label_life[i] = life
	return l


func _take_line(life: float) -> Line2D:
	var i: int = _line_next
	_line_next = (_line_next + 1) % LINES
	var line: Line2D = _lines[i]
	line.visible = true
	line.modulate = Color.WHITE
	_line_t[i] = 0.0
	_line_life[i] = life
	return line


## A pooled effect waits silent until burst() restarts it: one-shot particles, no glyph of its own.
static func _quiet(fx: Node2D) -> void:
	for child: Node in fx.get_children():
		if child is CPUParticles2D:
			var p := child as CPUParticles2D
			p.one_shot = true
			p.emitting = false
		elif child is CanvasItem:
			(child as CanvasItem).visible = false
