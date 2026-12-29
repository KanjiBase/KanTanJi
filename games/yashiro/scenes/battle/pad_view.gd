class_name PadView extends Node2D
## A build pad and the tower on it, if any: the tier's idle loop, ruins, health once hurt, the
## ability's charge and its button when full, a web, and the cooldown after a wrong answer.

const TOWER_SCALE: float = 0.7
const PAD_SCALE: float = 0.75
const BADGE_OFFSET := Vector2(0, -205)
const BADGE_RADIUS: float = 34.0
## A glyph per ability, drawn on its button (common kanji, so the brush font has them).
const ABILITY_GLYPH: Dictionary = {"archer": "矢", "onmyoji": "星", "monk": "縄", "miko": "日"}

var pad_id: String = ""
var tower_uid: int = 0

var _pad: Sprite2D
var _tower: AnimatedSprite2D
var _ruins: Sprite2D
var _badge: Label
## What the art shows, compared each frame so the art id is built only when the tower changes.
var _shown_uid: int = -1
var _shown_tier: int = 0
var _shown_branch: String = ""
var _shown_ruined: bool = false
var _has_tower: bool = false
var _hp_frac: float = 1.0
var _charge: float = 0.0
var _charged: bool = false
var _cooldown: float = 0.0
var _cooldown_total: float = 1.0
var _webbed: bool = false
var _pulse: float = 0.0
var _hint: bool = false
var _recoil: float = 0.0


func _init() -> void:
	_pad = Sprite2D.new()
	_pad.texture = Assets.texture(&"pad")
	_pad.centered = false
	_pad.offset = -Assets.anchor(&"pad")
	_pad.scale = Vector2(PAD_SCALE, PAD_SCALE)
	add_child(_pad)
	_ruins = Sprite2D.new()
	_ruins.texture = Assets.texture(&"tower.ruins")
	_ruins.centered = false
	_ruins.offset = -Assets.anchor(&"tower.ruins")
	_ruins.scale = Vector2(TOWER_SCALE, TOWER_SCALE)
	_ruins.visible = false
	add_child(_ruins)
	_tower = AnimatedSprite2D.new()
	_tower.centered = false
	_tower.scale = Vector2(TOWER_SCALE, TOWER_SCALE)
	_tower.visible = false
	add_child(_tower)
	_badge = UiTheme.brush_label("", 40, UiTheme.INK)
	_badge.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_badge.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_badge.size = Vector2(80, 80)
	_badge.position = BADGE_OFFSET - Vector2(40, 42)
	_badge.visible = false
	add_child(_badge)


func setup(id: String, at: Vector2) -> void:
	pad_id = id
	position = at


func sync(t: Tower, cooldown_left: float) -> void:
	tower_uid = t.uid if t != null else 0
	if _art_changed(t):
		_show_art(t)
	var hp: float = clampf(t.hp / t.max_hp, 0.0, 1.0) if t != null and not t.ruined else 1.0
	var charge: float = t.charge if t != null and not t.ruined else 0.0
	var webbed: bool = t != null and t.webbed_by != 0
	if cooldown_left > _cooldown:
		_cooldown_total = cooldown_left
	if hp != _hp_frac or absf(charge - _charge) > 0.004 or webbed != _webbed or cooldown_left != _cooldown:
		_hp_frac = hp
		_charge = charge
		_webbed = webbed
		_cooldown = cooldown_left
		queue_redraw()
	var charged: bool = charge >= 1.0
	if charged != _charged:
		_charged = charged
		_badge.visible = charged
		queue_redraw()
	_tower.modulate = Color(0.8, 0.8, 0.85) if webbed else Color.WHITE


## The empty-pad hint of the tutorial: a gentle pulse.
func show_hint(on: bool) -> void:
	if on != _hint:
		_hint = on
		queue_redraw()


## The idle loop of a tower at its tier: tower.<id>.t1|t2|t3a|t3b.idle.
func _art_for(t: Tower) -> StringName:
	var tier: String = "t%d" % t.tier
	if t.tier >= 3:
		tier = "t3" + (t.branch if t.branch != "" else "a")
	return StringName("tower.%s.%s.idle" % [t.tower_id, tier])


func _art_changed(t: Tower) -> bool:
	if t == null:
		return _has_tower
	return not _has_tower or t.uid != _shown_uid or t.tier != _shown_tier or t.branch != _shown_branch or t.ruined != _shown_ruined


func _show_art(t: Tower) -> void:
	_has_tower = t != null
	_shown_uid = t.uid if t != null else -1
	_shown_tier = t.tier if t != null else 0
	_shown_branch = t.branch if t != null else ""
	_shown_ruined = t != null and t.ruined
	_ruins.visible = _shown_ruined
	_tower.visible = _has_tower and not _shown_ruined
	if _tower.visible:
		var id: StringName = _art_for(t)
		_tower.sprite_frames = Assets.frames(id)
		_tower.offset = -Assets.anchor(id)
		# Towers side by side should not breathe in step.
		_tower.play(&"default")
		_tower.frame = t.uid % 4
	else:
		_tower.stop()
	_badge.text = str(ABILITY_GLYPH.get(t.tower_id, "")) if t != null else ""
	queue_redraw()


func is_charged() -> bool:
	return _charged


func badge_contains(point: Vector2) -> bool:
	return _charged and (point - position - BADGE_OFFSET).length() <= BADGE_RADIUS + 14.0


func muzzle() -> Vector2:
	return position + Vector2(0, -140)


func recoil() -> void:
	_recoil = 0.12


func advance(delta: float) -> void:
	if _recoil > 0.0:
		_recoil = maxf(0.0, _recoil - delta)
		var k: float = _recoil / 0.12
		_tower.scale = Vector2(TOWER_SCALE * (1.0 + 0.06 * k), TOWER_SCALE * (1.0 - 0.08 * k))
	if _charged or _hint:
		_pulse += delta * 4.0
		_badge.scale = Vector2.ONE * (1.0 + 0.08 * sin(_pulse))
		_badge.pivot_offset = _badge.size / 2.0
		if _hint:
			queue_redraw()


func _draw() -> void:
	if _hint and not _has_tower:
		draw_arc(Vector2(0, -6), 64.0 + 6.0 * sin(_pulse), 0.0, TAU, 40, Color(UiTheme.GOLD, 0.8), 5.0)
	if _cooldown > 0.0:
		var frac: float = clampf(_cooldown / maxf(_cooldown_total, 0.01), 0.0, 1.0)
		draw_circle(Vector2(0, -60), 34.0, Color(UiTheme.INDIGO, 0.75))
		draw_arc(Vector2(0, -60), 34.0, -PI / 2.0, -PI / 2.0 + TAU * frac, 32, UiTheme.FROST, 7.0)
	if not _has_tower or _shown_ruined:
		return
	if _webbed:
		for i: int in 5:
			var a: float = TAU * i / 5.0
			draw_line(Vector2(0, -80), Vector2(0, -80) + Vector2(cos(a), sin(a)) * 70.0, Color(1, 1, 1, 0.8), 3.0)
		draw_arc(Vector2(0, -80), 45.0, 0.0, TAU, 20, Color(1, 1, 1, 0.7), 2.0)
	if _hp_frac < 1.0:
		var r := Rect2(-46, 6, 92, 9)
		draw_rect(r.grow(3.0), UiTheme.INK)
		draw_rect(r, UiTheme.INDIGO)
		draw_rect(Rect2(r.position, Vector2(r.size.x * _hp_frac, r.size.y)), UiTheme.VERMILION if _hp_frac < 0.35 else UiTheme.BAMBOO)
	if _charged:
		draw_circle(BADGE_OFFSET, BADGE_RADIUS + 10.0, Color(UiTheme.GOLD, 0.35))
		draw_circle(BADGE_OFFSET, BADGE_RADIUS, UiTheme.GOLD)
		draw_arc(BADGE_OFFSET, BADGE_RADIUS, 0.0, TAU, 32, UiTheme.INK, 4.0)
	elif _charge > 0.0:
		draw_arc(Vector2(0, 0), 52.0, PI * 0.15, PI * 0.85, 24, Color(UiTheme.INK, 0.35), 8.0)
		draw_arc(Vector2(0, 0), 52.0, PI * 0.85 - PI * 0.7 * _charge, PI * 0.85, 24, UiTheme.GOLD, 6.0)
