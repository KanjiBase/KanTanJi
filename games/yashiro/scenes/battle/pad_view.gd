class_name PadView extends Node2D
## A build pad and the tower on it, if any: the tier's idle loop (and its attack loop on a shot),
## a soft shadow, ruins marked for rebuilding, a health bar once hurt, the ability's charge, its
## button when full and its cooldown ring after a cast, a web, the cooldown after a wrong answer,
## the warning of a yokai about to strike it, a lock when it cannot be built on now, and its range
## circle (with a blizzard's cut) while it is selected or the snow is up.

const TOWER_SCALE: float = 0.7
const PAD_SCALE: float = 0.75
const BADGE_OFFSET := Vector2(0, -205)
const BADGE_RADIUS: float = 34.0
## The warning sits on the tower's body, where a tower at the board's top edge still shows it.
const THREAT_OFFSET := Vector2(0, -96)
## A pad this close to the map's top edge has its tower reach under the HUD's top strip: its
## ability badge and threat mark sit beside the tower instead of above it.
const TOP_ROW_Y: float = 230.0
const BADGE_SIDE := Vector2(100, 0)
const THREAT_SIDE := Vector2(-100, 0)
const HIT_FLASH_SECONDS: float = 0.25
const LOCK_SECONDS: float = 1.6
## A glyph per ability, drawn on its button (common kanji, so the brush font has them).
const ABILITY_GLYPH: Dictionary = {"archer": "矢", "onmyoji": "星", "monk": "縄", "miko": "日"}

var pad_id: String = ""
var tower_uid: int = 0

var _shadow: Sprite2D
var _pad: Sprite2D
var _tower: AnimatedSprite2D
var _ruins: Sprite2D
var _badge: Label
var _overlay: Node2D
var _note: Label
var _ruins_note: Label
## What the art shows, compared each frame so the art id is built only when the tower changes.
var _shown_uid: int = -1
var _shown_tier: int = 0
var _shown_branch: String = ""
var _shown_ruined: bool = false
var _has_tower: bool = false
var _idle_frames: SpriteFrames
var _attack_frames: SpriteFrames
var _hp_frac: float = 1.0
var _charge: float = 0.0
var _charged: bool = false
var _cooldown: float = 0.0
var _cooldown_total: float = 1.0
var _ability_cool: float = 0.0
var _ability_total: float = 1.0
var _webbed: bool = false
var _pulse: float = 0.0
var _hint: bool = false
var _recoil: float = 0.0
var _hit_left: float = 0.0
var _threat_left: float = 0.0
var _threat_total: float = 1.0
var _lock_left: float = 0.0
var _range: float = 0.0
var _range_cut: float = 0.0
var _show_range: bool = false


func _init() -> void:
	_shadow = Sprite2D.new()
	_shadow.texture = SoftShadow.texture()
	_shadow.scale = Vector2(1.5, 0.55)
	_shadow.position = Vector2(0, -4)
	_shadow.visible = false
	add_child(_shadow)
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
	_tower.animation_finished.connect(_on_attack_done)
	add_child(_tower)
	_badge = UiTheme.brush_label("", 40, UiTheme.INK)
	_badge.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_badge.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_badge.size = Vector2(80, 80)
	_badge.position = BADGE_OFFSET - Vector2(40, 42)
	_badge.visible = false
	add_child(_badge)
	# Above every yokai walking past, so a warning or a lock is never hidden behind one.
	_overlay = Node2D.new()
	_overlay.z_index = 20
	_overlay.draw.connect(_draw_overlay)
	add_child(_overlay)
	_ruins_note = UiTheme.label("", 22, UiTheme.WASHI, 6)
	_ruins_note.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_ruins_note.size = Vector2(240, 30)
	_ruins_note.position = Vector2(-120, 14)
	_ruins_note.visible = false
	_overlay.add_child(_ruins_note)
	_note = UiTheme.label("", 24, UiTheme.WASHI, 6)
	_note.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_note.size = Vector2(260, 34)
	_note.position = Vector2(-130, -150)
	_note.visible = false
	_overlay.add_child(_note)


func _ready() -> void:
	_ruins_note.text = tr("pad.ruins")


func setup(id: String, at: Vector2) -> void:
	pad_id = id
	position = at
	_badge.position = badge_offset() - Vector2(40, 42)


## Where the ability badge is drawn, from the pad.
func badge_offset() -> Vector2:
	return BADGE_SIDE if position.y < TOP_ROW_Y else BADGE_OFFSET


## Where the warning of a coming strike is drawn, from the pad.
func threat_offset() -> Vector2:
	return THREAT_SIDE if position.y < TOP_ROW_Y else THREAT_OFFSET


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
	if _hit_left <= 0.0:
		_tower.modulate = Color(0.8, 0.8, 0.85) if webbed else Color.WHITE


## The ability's wait after a cast (ARCHITECTURE "Additions": Tower.cooldown_left), as a ring.
func sync_ability(cooldown_left: float, total: float) -> void:
	if absf(cooldown_left - _ability_cool) > 0.05 or (cooldown_left == 0.0) != (_ability_cool == 0.0):
		_ability_cool = cooldown_left
		_ability_total = maxf(total, 0.01)
		queue_redraw()


func ability_cooling() -> bool:
	return _ability_cool > 0.0


## The empty-pad hint of the tutorial: a gentle pulse.
func show_hint(on: bool) -> void:
	if on != _hint:
		_hint = on
		queue_redraw()


## The tower's reach, drawn while it is selected or a blizzard cuts it (`cut`: the share lost).
func show_range(on: bool, range_px: float = 0.0, cut: float = 0.0) -> void:
	if on == _show_range and is_equal_approx(range_px, _range) and is_equal_approx(cut, _range_cut):
		return
	_show_range = on
	_range = range_px
	_range_cut = cut
	queue_redraw()


func range_shown() -> bool:
	return _show_range


## A yokai will strike this tower in `seconds`: a warning sign with a countdown ring over it.
func threaten(seconds: float) -> void:
	_threat_left = maxf(seconds, 0.6)
	_threat_total = _threat_left
	_overlay.queue_redraw()


func is_threatened() -> bool:
	return _threat_left > 0.0


## The blow was called off (its striker stunned, bound or sealed in time).
func calm() -> void:
	_threat_left = 0.0
	_overlay.queue_redraw()


## Struck: the tower flashes red.
func struck() -> void:
	_hit_left = HIT_FLASH_SECONDS
	_threat_left = 0.0


## Build, upgrade and repair wait for Prepare: a lock and why, for a moment.
func say_locked(text: String) -> void:
	_note.text = text
	_note.visible = true
	_lock_left = LOCK_SECONDS
	_overlay.queue_redraw()


## Another action started: the lock's note has said its piece.
func clear_locked() -> void:
	if _lock_left <= 0.0:
		return
	_lock_left = 0.0
	_note.visible = false
	_overlay.queue_redraw()


func lock_note() -> String:
	return _note.text if _note.visible else ""


## The idle loop of a tower at its tier: tower.<id>.t1|t2|t3a|t3b.idle.
func _art_for(t: Tower) -> StringName:
	return StringName("tower.%s.%s.idle" % [t.tower_id, _tier_key(t)])


static func _tier_key(t: Tower) -> String:
	if t.tier >= 3:
		return "t3" + (t.branch if t.branch != "" else "a")
	return "t%d" % t.tier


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
	_ruins_note.visible = _shown_ruined
	_tower.visible = _has_tower and not _shown_ruined
	_shadow.visible = _has_tower
	_attack_frames = null
	if _tower.visible:
		var id: StringName = _art_for(t)
		_idle_frames = Assets.frames(id)
		_attack_frames = Assets.frames(StringName("tower.%s.%s.attack" % [t.tower_id, _tier_key(t)]))
		_tower.sprite_frames = _idle_frames
		_tower.offset = -Assets.anchor(id)
		# Towers side by side should not breathe in step.
		_tower.play(&"default")
		_tower.frame = t.uid % 4
	else:
		_tower.stop()
	_badge.text = str(ABILITY_GLYPH.get(t.tower_id, "")) if t != null else ""
	queue_redraw()
	_overlay.queue_redraw()


func is_charged() -> bool:
	return _charged


func badge_contains(point: Vector2) -> bool:
	return _charged and (point - position - badge_offset()).length() <= BADGE_RADIUS + 14.0


func muzzle() -> Vector2:
	return position + Vector2(0, -140)


## A shot: the attack loop once when the art has one, and a recoil either way.
func recoil() -> void:
	_recoil = 0.12
	if _attack_frames != null and _tower.sprite_frames != _attack_frames:
		_tower.sprite_frames = _attack_frames
		_tower.play(&"default")


func _on_attack_done() -> void:
	if _tower.sprite_frames == _attack_frames and _idle_frames != null:
		_tower.sprite_frames = _idle_frames
		_tower.play(&"default")


func advance(delta: float) -> void:
	if _recoil > 0.0:
		_recoil = maxf(0.0, _recoil - delta)
		var k: float = _recoil / 0.12
		_tower.scale = Vector2(TOWER_SCALE * (1.0 + 0.06 * k), TOWER_SCALE * (1.0 - 0.08 * k))
	if _hit_left > 0.0:
		_hit_left = maxf(0.0, _hit_left - delta)
		var k: float = _hit_left / HIT_FLASH_SECONDS
		_tower.modulate = Color.WHITE.lerp(Color(1.8, 0.45, 0.35), k)
		_tower.position.x = sin(_hit_left * 90.0) * 5.0 * k
	if _threat_left > 0.0:
		_threat_left = maxf(0.0, _threat_left - delta)
		_overlay.queue_redraw()
	if _lock_left > 0.0:
		_lock_left = maxf(0.0, _lock_left - delta)
		_note.modulate.a = clampf(_lock_left / 0.3, 0.0, 1.0)
		if _lock_left <= 0.0:
			_note.visible = false
		_overlay.queue_redraw()
	if _charged or _hint:
		_pulse += delta * 4.0
		_badge.scale = Vector2.ONE * (1.0 + 0.08 * sin(_pulse))
		_badge.pivot_offset = _badge.size / 2.0
		if _hint:
			queue_redraw()
	if _ability_cool > 0.0:
		_ability_cool = maxf(0.0, _ability_cool - delta)


func _draw() -> void:
	if _show_range and _range > 0.0:
		_draw_range()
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
		var r := Rect2(-56, 8, 112, 12)
		draw_rect(r.grow(3.0), UiTheme.INK)
		draw_rect(r, UiTheme.INDIGO)
		draw_rect(Rect2(r.position, Vector2(r.size.x * _hp_frac, r.size.y)), UiTheme.VERMILION if _hp_frac < 0.35 else (UiTheme.GOLD if _hp_frac < 0.7 else UiTheme.BAMBOO))
	if _charged:
		var badge: Vector2 = badge_offset()
		draw_circle(badge, BADGE_RADIUS + 10.0, Color(UiTheme.GOLD, 0.35))
		draw_circle(badge, BADGE_RADIUS, UiTheme.GOLD)
		draw_arc(badge, BADGE_RADIUS, 0.0, TAU, 32, UiTheme.INK, 4.0)
	elif _ability_cool > 0.0:
		# The ability rests after a cast: a grey ring empties back to the charge arc.
		var k: float = clampf(_ability_cool / _ability_total, 0.0, 1.0)
		draw_arc(Vector2(0, 0), 60.0, 0.0, TAU, 40, Color(UiTheme.INK, 0.4), 8.0)
		draw_arc(Vector2(0, 0), 60.0, -PI / 2.0, -PI / 2.0 + TAU * k, 40, Color(UiTheme.FROST, 0.85), 5.0)
	elif _charge > 0.0:
		draw_arc(Vector2(0, 0), 52.0, PI * 0.15, PI * 0.85, 24, Color(UiTheme.INK, 0.35), 8.0)
		draw_arc(Vector2(0, 0), 52.0, PI * 0.85 - PI * 0.7 * _charge, PI * 0.85, 24, UiTheme.GOLD, 6.0)


## The full reach faint; under a blizzard the cut band shaded and the reach left drawn solid.
func _draw_range() -> void:
	var reach: float = _range * (1.0 - _range_cut)
	draw_circle(Vector2.ZERO, reach, Color(UiTheme.WASHI, 0.08))
	if _range_cut > 0.0:
		draw_arc(Vector2.ZERO, (_range + reach) / 2.0, 0.0, TAU, 64, Color(UiTheme.FROST, 0.22), _range - reach)
		draw_arc(Vector2.ZERO, _range, 0.0, TAU, 64, Color(UiTheme.FROST, 0.5), 2.0)
	draw_arc(Vector2.ZERO, reach, 0.0, TAU, 64, Color(UiTheme.WASHI, 0.7), 4.0)


func _draw_overlay() -> void:
	if _threat_left > 0.0 and _has_tower and not _shown_ruined:
		var k: float = clampf(_threat_left / _threat_total, 0.0, 1.0)
		var beat: float = 1.0 + 0.12 * sin(_threat_left * 14.0)
		var at: Vector2 = threat_offset()
		_overlay.draw_arc(Vector2(0, -6), 76.0 * beat, 0.0, TAU, 40, Color(UiTheme.VERMILION, 0.8), 6.0)
		_overlay.draw_circle(at, 34.0 * beat, UiTheme.INK)
		_overlay.draw_circle(at, 29.0 * beat, UiTheme.VERMILION)
		_overlay.draw_arc(at, 42.0, -PI / 2.0, -PI / 2.0 + TAU * k, 36, UiTheme.GOLD, 7.0)
		var tex: Texture2D = Assets.texture(&"ui.threat")
		_overlay.draw_texture_rect(tex, Rect2(at - Vector2(26, 26) * beat, Vector2(52, 52) * beat), false)
	if _lock_left > 0.0:
		var a: float = clampf(_lock_left / 0.3, 0.0, 1.0)
		var at := Vector2(0, -186)
		_overlay.draw_circle(at, 30.0, Color(UiTheme.INK, 0.85 * a))
		_overlay.draw_rect(Rect2(at + Vector2(-14, -2), Vector2(28, 22)), Color(UiTheme.GOLD, a))
		_overlay.draw_arc(at + Vector2(0, -2), 10.0, PI, TAU, 12, Color(UiTheme.GOLD, a), 5.0)


## One soft round shadow texture, shared by towers and yokai.
class SoftShadow:
	static var _texture: Texture2D

	static func texture() -> Texture2D:
		if _texture == null:
			var g := Gradient.new()
			g.set_color(0, Color(0, 0, 0, 0.42))
			g.set_color(1, Color(0, 0, 0, 0.0))
			var t := GradientTexture2D.new()
			t.gradient = g
			t.fill = GradientTexture2D.FILL_RADIAL
			t.fill_from = Vector2(0.5, 0.5)
			t.fill_to = Vector2(1.0, 0.5)
			t.width = 64
			t.height = 64
			_texture = t
		return _texture
