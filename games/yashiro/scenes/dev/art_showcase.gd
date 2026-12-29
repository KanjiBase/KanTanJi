extends Node2D
## Every asset on one board, for Movie Maker frames and for judging the style:
##   godot --path games/yashiro --write-movie shots/showcase.png --fixed-fps 30 --quit-after 90 \
##         res://scenes/dev/art_showcase.tscn
## Page 1 (towers, yokai) shows for the first 45 frames, page 2 (world, UI, effects) after.
## Pass `-- page=1` or `-- page=2` to hold one page.

const PAGE_FRAMES := 45
const TOWERS := ["archer", "onmyoji", "monk", "miko"]
const TIERS := ["t1", "t2", "t3a", "t3b"]
const YOKAI := ["kappa", "tengu", "kitsune", "hitodama", "nopperabo", "kamaitachi", "oni", "tsuchigumo"]
const FX := ["hit", "shatter", "ink", "lightning", "frost", "fire", "stun", "heal", "gold"]
const INK := Color("#22201d")
const WASHI := Color("#f3ead8")
const INDIGO := Color("#1f2a44")

var _pages: Array[Node2D] = []
var _held := 0
var _frame := 0


func _ready() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("page="):
			_held = int(arg.substr(5))
	var bg := ColorRect.new()
	bg.color = WASHI
	bg.size = Vector2(1920, 1080)
	add_child(bg)
	_pages = [_page_one(), _page_two()]
	for p in _pages:
		add_child(p)
	var paper := CanvasLayer.new()
	paper.layer = 10
	var overlay := ColorRect.new()
	overlay.size = Vector2(1920, 1080)
	overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var mat := ShaderMaterial.new()
	mat.shader = Assets.shader(&"washi")
	overlay.material = mat
	paper.add_child(overlay)
	add_child(paper)
	_show(0 if _held != 2 else 1)


func _process(_delta: float) -> void:
	_frame += 1
	if _held == 0:
		_show(0 if _frame < PAGE_FRAMES else 1)


func _show(index: int) -> void:
	for i in _pages.size():
		_pages[i].visible = i == index


# -- page 1: towers and yokai -------------------------------------------------------------
func _page_one() -> Node2D:
	var page := Node2D.new()
	_title(page, "社 Yashiro", "towers · yokai")
	for c in TIERS.size():
		_label(page, TIERS[c], Vector2(110 + c * 200, 128), 26)
	for r in TOWERS.size():
		_label(page, TOWERS[r], Vector2(18, 250 + r * 214), 24, HORIZONTAL_ALIGNMENT_LEFT)
		for c in TIERS.size():
			_sprite(page, "tower.%s.%s" % [TOWERS[r], TIERS[c]], Vector2(210 + c * 200, 360 + r * 214), 0.82)
	_sprite(page, "tower.ruins", Vector2(1000, 360), 0.82)
	_label(page, "ruins", Vector2(910, 128), 26)
	_sprite(page, "pad", Vector2(1000, 560), 0.82)
	_sprite(page, "pad.locked", Vector2(1000, 760), 0.82)
	_label(page, "pad · locked", Vector2(910, 860), 22)

	var ground := TextureRect.new()
	ground.texture = Assets.texture(&"map.bamboo_grove.ground")
	ground.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	ground.stretch_mode = TextureRect.STRETCH_TILE
	ground.position = Vector2(1120, 130)
	ground.size = Vector2(770, 910)
	page.add_child(ground)
	for row in 3:
		var line := Line2D.new()
		line.texture = Assets.texture(&"map.path.dirt")
		line.texture_mode = Line2D.LINE_TEXTURE_TILE
		line.texture_repeat = CanvasItem.TEXTURE_REPEAT_ENABLED
		line.width = 90
		var y := 330.0 + row * 290.0
		line.points = PackedVector2Array([Vector2(1120, y), Vector2(1890, y)])
		page.add_child(line)
	for i in YOKAI.size():
		var big: bool = YOKAI[i] in ["oni", "tsuchigumo"]
		var pos := Vector2(1210 + (i % 3) * 250, 350 + (i / 3) * 290)
		if big:
			pos = Vector2(1300 + (i - 6) * 360, 930)
		var spr := _walker(page, YOKAI[i], pos)
		if YOKAI[i] == "kappa":
			_overlay(page, "yokai.shield", pos + Vector2(0, -50))
		if YOKAI[i] == "kitsune":
			_overlay(page, "yokai.shield.cracked", pos + Vector2(0, -50))
		if YOKAI[i] == "tengu":
			var glow := _overlay(page, "yokai.gold", pos + Vector2(0, -50))
			page.move_child(glow, spr.get_index())
		_label(page, YOKAI[i], pos + Vector2(-70, 12), 22, HORIZONTAL_ALIGNMENT_CENTER, WASHI)
	return page


# -- page 2: world, shrine, UI, effects ----------------------------------------------------
func _page_two() -> Node2D:
	var page := Node2D.new()
	_title(page, "社 Yashiro", "maps · shrine · UI · effects")
	var maps := [["bamboo_grove", "dirt"], ["mountain_pass", "dirt"], ["castle_town", "stone"]]
	for i in maps.size():
		var origin := Vector2(30 + i * 630, 120)
		var ground := TextureRect.new()
		ground.texture = Assets.texture(StringName("map.%s.ground" % maps[i][0]))
		ground.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		ground.stretch_mode = TextureRect.STRETCH_TILE
		ground.position = origin
		ground.size = Vector2(610, 420)
		page.add_child(ground)
		var line := Line2D.new()
		line.texture = Assets.texture(StringName("map.path." + maps[i][1]))
		line.texture_mode = Line2D.LINE_TEXTURE_TILE
		line.texture_repeat = CanvasItem.TEXTURE_REPEAT_ENABLED
		line.width = 80
		line.joint_mode = Line2D.LINE_JOINT_ROUND
		line.points = PackedVector2Array([origin + Vector2(0, 300), origin + Vector2(200, 250),
				origin + Vector2(380, 330), origin + Vector2(610, 280)])
		page.add_child(line)
		_label(page, maps[i][0], origin + Vector2(10, 8), 22, HORIZONTAL_ALIGNMENT_LEFT, WASHI)
	var props := [["map.prop.bamboo", Vector2(80, 520), 0.7], ["map.prop.rock", Vector2(300, 400), 0.8],
			["map.prop.lantern", Vector2(250, 250), 0.8], ["map.prop.grass", Vector2(430, 460), 1.0],
			["map.prop.torii", Vector2(520, 330), 0.7],
			["map.prop.pine", Vector2(740, 330), 0.75], ["map.prop.lantern", Vector2(900, 250), 0.8],
			["map.prop.rock", Vector2(1000, 470), 0.7], ["shrine.base", Vector2(1120, 420), 0.85],
			["map.prop.house", Vector2(1390, 330), 0.7], ["map.prop.bridge", Vector2(1610, 420), 0.75],
			["map.prop.house", Vector2(1800, 300), 0.6]]
	for p: Array in props:
		_sprite(page, p[0], p[1], p[2])
	var shrine := [["shrine.torii", 0.55], ["shrine.lanterns", 0.6], ["shrine.komainu", 0.7], ["shrine.sakura", 0.55],
			["shrine.ema", 0.6], ["shrine.omikuji", 0.6], ["shrine.saisen", 0.7]]
	for i in shrine.size():
		_sprite(page, shrine[i][0], Vector2(90 + i * 150, 700), shrine[i][1])
	_label(page, "shrine upgrades and rituals", Vector2(20, 712), 20, HORIZONTAL_ALIGNMENT_LEFT)

	var panel := NinePatchRect.new()
	panel.texture = Assets.texture(&"ui.panel")
	var m: Array = Assets.patch(&"ui.panel")
	panel.patch_margin_left = m[0]
	panel.patch_margin_top = m[1]
	panel.patch_margin_right = m[2]
	panel.patch_margin_bottom = m[3]
	panel.position = Vector2(1100, 560)
	panel.size = Vector2(790, 230)
	page.add_child(panel)
	var buttons := ["ui.button", "ui.button.pressed", "ui.button.secondary", "ui.button.disabled"]
	var words := ["建てる", "押した", "戻る", "無理"]
	for i in buttons.size():
		var b := NinePatchRect.new()
		b.texture = Assets.texture(StringName(buttons[i]))
		var bm: Array = Assets.patch(StringName(buttons[i]))
		b.patch_margin_left = bm[0]
		b.patch_margin_top = bm[1]
		b.patch_margin_right = bm[2]
		b.patch_margin_bottom = bm[3]
		b.position = Vector2(1130 + i * 185, 590)
		b.size = Vector2(170, 76)
		page.add_child(b)
		_label(page, words[i], b.position + Vector2(0, 14), 28, HORIZONTAL_ALIGNMENT_CENTER, WASHI, 170.0)
	var icons := ["ui.icon.spirit", "ui.icon.life", "ui.icon.bamboo", "ui.icon.combo"]
	var counts := ["霊 120", "10", "812", "×2"]
	for i in icons.size():
		_sprite_centered(page, icons[i], Vector2(1160 + i * 190, 730), 0.6)
		_label(page, counts[i], Vector2(1195 + i * 190, 712), 30, HORIZONTAL_ALIGNMENT_LEFT)
	var charms := ["charm.omamori.yakuyoke", "charm.omamori.hissho", "charm.omamori.gakugyo", "charm.ofuda",
			"charm.shimenawa", "charm.morijio", "charm.omiki"]
	for i in charms.size():
		_sprite_centered(page, charms[i], Vector2(1150 + i * 105, 860), 0.75)
	var projectiles := ["projectile.arrow", "projectile.talisman", "projectile.bell", "projectile.light"]
	for i in projectiles.size():
		_sprite_centered(page, projectiles[i], Vector2(1180 + i * 70, 990), 1.0)
	var brush := Label.new()
	brush.text = "電車"
	brush.add_theme_font_override(&"font", Assets.font(&"brush"))
	brush.add_theme_font_size_override(&"font_size", 110)
	brush.add_theme_color_override(&"font_color", Color("#d8432e"))
	brush.position = Vector2(1500, 930)
	page.add_child(brush)

	var strip := ColorRect.new()
	strip.color = INDIGO
	strip.position = Vector2(0, 800)
	strip.size = Vector2(1080, 280)
	page.add_child(strip)
	# ink is drawn on paper in the game, so it gets a patch of paper here
	var paper := ColorRect.new()
	paper.color = WASHI
	paper.position = Vector2(254, 850)
	paper.size = Vector2(120, 180)
	page.add_child(paper)
	for i in FX.size():
		var pos := Vector2(70 + i * 118, 940)
		var fx := Assets.scene(StringName("particles." + FX[i])).instantiate() as Node2D
		fx.position = pos
		page.add_child(fx)
		_label(page, FX[i], pos + Vector2(-60, 90), 20, HORIZONTAL_ALIGNMENT_CENTER, WASHI)
	_label(page, "effects (looping)", Vector2(20, 808), 20, HORIZONTAL_ALIGNMENT_LEFT, WASHI)
	return page


# -- helpers ------------------------------------------------------------------------------
func _title(page: Node2D, text: String, sub: String) -> void:
	var t := Label.new()
	t.text = text
	t.add_theme_font_override(&"font", Assets.font(&"brush"))
	t.add_theme_font_size_override(&"font_size", 72)
	t.add_theme_color_override(&"font_color", INK)
	t.position = Vector2(24, 4)
	page.add_child(t)
	_label(page, sub, Vector2(420, 40), 30, HORIZONTAL_ALIGNMENT_LEFT)


func _label(page: Node2D, text: String, pos: Vector2, size: int,
		align: HorizontalAlignment = HORIZONTAL_ALIGNMENT_CENTER, color: Color = INK, width: float = 140.0) -> Label:
	var l := Label.new()
	l.text = text
	l.horizontal_alignment = align
	l.size = Vector2(width, size * 1.4)
	l.position = pos
	l.add_theme_font_override(&"font", Assets.font(&"ui"))
	l.add_theme_font_size_override(&"font_size", size)
	l.add_theme_color_override(&"font_color", color)
	l.add_theme_color_override(&"font_outline_color", INK if color == WASHI else WASHI)
	l.add_theme_constant_override(&"outline_size", 6)
	page.add_child(l)
	return l


## A sprite stood on its anchor (the ground point under it).
func _sprite(page: Node2D, id: String, ground: Vector2, s: float) -> Sprite2D:
	var spr := Sprite2D.new()
	spr.texture = Assets.texture(StringName(id))
	spr.centered = false
	spr.offset = -Assets.anchor(StringName(id))
	spr.position = ground
	spr.scale = Vector2(s, s)
	page.add_child(spr)
	return spr


func _sprite_centered(page: Node2D, id: String, pos: Vector2, s: float) -> Sprite2D:
	var spr := Sprite2D.new()
	spr.texture = Assets.texture(StringName(id))
	spr.position = pos
	spr.scale = Vector2(s, s)
	page.add_child(spr)
	return spr


func _overlay(page: Node2D, id: String, pos: Vector2) -> Sprite2D:
	return _sprite_centered(page, id, pos, 1.0)


func _walker(page: Node2D, kind: String, ground: Vector2) -> AnimatedSprite2D:
	var id := StringName("yokai.%s.walk" % kind)
	var spr := AnimatedSprite2D.new()
	spr.sprite_frames = Assets.frames(id)
	spr.centered = false
	spr.offset = -Assets.anchor(id)
	spr.position = ground
	page.add_child(spr)
	spr.play(&"default")
	return spr
