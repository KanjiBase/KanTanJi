extends Node2D
## Every asset on one board, for Movie Maker frames and for judging the style:
##   godot --path games/yashiro --write-movie shots/showcase.png --fixed-fps 30 --quit-after 90 \
##         res://scenes/dev/art_showcase.tscn
## Each page shows for 45 frames in turn: 1 towers and yokai, 2 world, UI and effects, 3 a battle
## board at the size a phone shows it, 4 the night map with its lights and fog, 5 the battle UI,
## 6 the title screen. Pass `-- page=<n>` to hold one page.

const PAGE_FRAMES := 45
const TOWERS := ["archer", "onmyoji", "monk", "miko"]
const TIERS := ["t1", "t2", "t3a", "t3b"]
const YOKAI := ["kappa", "tengu", "kitsune", "hitodama", "nopperabo", "kamaitachi", "oni", "tsuchigumo"]
const FX := ["hit", "shatter", "ink", "lightning", "frost", "fire", "stun", "heal", "gold"]
const INK := Color("#22201d")
const WASHI := Color("#f3ead8")
const INDIGO := Color("#1f2a44")
const VERMILION := Color("#d8432e")
## the night map's CanvasModulate (ARCHITECTURE "Assets")
const NIGHT_TINT := Color("#5a6894")

var _pages: Array[Node2D] = []
var _held := 0
var _frame := 0
var _fog: TextureRect


func _ready() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("page="):
			_held = int(arg.substr(5))
	var bg := ColorRect.new()
	bg.color = WASHI
	bg.size = Vector2(1920, 1080)
	add_child(bg)
	_pages = [_page_one(), _page_two(), _page_board(), _page_night(), _page_ui(), _page_title()]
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
	_show(maxi(_held - 1, 0))


func _process(_delta: float) -> void:
	_frame += 1
	if _fog != null:
		_fog.position.x = -fmod(_frame * 1.5, 1024.0)
	if _held == 0:
		_show(mini(_frame / PAGE_FRAMES, _pages.size() - 1))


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
			_animated(page, "tower.%s.%s.idle" % [TOWERS[r], TIERS[c]], Vector2(210 + c * 200, 360 + r * 214), 0.82)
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


# -- page 3: a battle board at phone size --------------------------------------------------
## Towers at 0.55 (about 140 px tall) and yokai at 0.8 are what a 6" phone shows of the 1920x1080
## board, so this page is where silhouettes are judged.
func _page_board() -> Node2D:
	var page := Node2D.new()
	_ground(page, &"map.bamboo_grove.ground", Rect2(0, 0, 1920, 760))
	var path := PackedVector2Array([Vector2(-40, 300), Vector2(360, 240), Vector2(700, 420), Vector2(1100, 380),
			Vector2(1420, 200), Vector2(1960, 300)])
	_path(page, &"map.path.dirt", path, 130)
	var towers := [["archer", "t1", Vector2(220, 160)], ["archer", "t2", Vector2(520, 470)],
			["archer", "t3a", Vector2(860, 280)], ["archer", "t3b", Vector2(1260, 560)],
			["onmyoji", "t2", Vector2(1560, 450)], ["monk", "t3a", Vector2(1780, 170)],
			["miko", "t1", Vector2(980, 650)], ["miko", "t3b", Vector2(240, 520)]]
	for t: Array in towers:
		_sprite(page, "pad", t[2], 0.55)
		_animated(page, "tower.%s.%s.idle" % [t[0], t[1]], t[2] + Vector2(0, -4), 0.55)
	var walkers := [["kappa", Vector2(140, 290)], ["tengu", Vector2(420, 262)], ["kitsune", Vector2(600, 370)],
			["kamaitachi", Vector2(760, 430)], ["hitodama", Vector2(1000, 400)], ["nopperabo", Vector2(1180, 345)],
			["oni", Vector2(1380, 250)], ["tsuchigumo", Vector2(1700, 270)]]
	for w: Array in walkers:
		var spr := _walker(page, w[0], w[1])
		spr.scale = Vector2(0.8, 0.8)
		if w[0] == "kappa":
			_shield_layers(page, w[1] + Vector2(0, -40), 2, false)
		if w[0] == "oni":
			_shield_layers(page, w[1] + Vector2(0, -70), 3, true)
	_label(page, "phone size: towers 0.55, yokai 0.8", Vector2(20, 700), 22, HORIZONTAL_ALIGNMENT_LEFT, WASHI, 600.0)
	var states := ["walk", "hurt", "death"]
	for i in YOKAI.size():
		var x := 60 + i * 236
		for j in states.size():
			var at := Vector2(x + j * 72, 1000)
			if states[j] == "walk":
				var spr := _walker(page, YOKAI[i], at)
				spr.scale = Vector2(0.6, 0.6)
			else:
				_sprite(page, "yokai.%s.%s" % [YOKAI[i], states[j]], at, 0.6)
		_label(page, YOKAI[i], Vector2(x - 30, 1020), 18, HORIZONTAL_ALIGNMENT_CENTER, INK, 200.0)
	_label(page, "walk · hurt · death (dissolve-ready)", Vector2(20, 770), 20, HORIZONTAL_ALIGNMENT_LEFT, INK, 600.0)
	return page


# -- page 4: the night map ----------------------------------------------------------------
func _page_night() -> Node2D:
	var page := Node2D.new()
	_ground(page, &"map.mountain_pass.ground", Rect2(0, 0, 1920, 1080))
	_path(page, &"map.path.dirt", PackedVector2Array([Vector2(-40, 820), Vector2(500, 700), Vector2(900, 760),
			Vector2(1300, 560), Vector2(1960, 600)]), 130)
	_path(page, &"map.path.dirt", PackedVector2Array([Vector2(300, -40), Vector2(520, 300), Vector2(900, 760)]), 130)
	var dark := CanvasModulate.new()
	dark.color = NIGHT_TINT
	page.add_child(dark)
	for p: Array in [["map.prop.pine", Vector2(160, 420), 0.8], ["map.prop.rock", Vector2(1100, 900), 0.8],
			["map.prop.pine", Vector2(1760, 380), 0.9], ["shrine.base", Vector2(1700, 1000), 0.8]]:
		_sprite(page, p[0], p[1], p[2])
	for pos: Vector2 in [Vector2(760, 640), Vector2(1180, 470), Vector2(420, 560), Vector2(1520, 800)]:
		_sprite(page, "map.prop.lantern", pos, 0.7)
		_lantern_light(page, pos + Vector2(0, -68))
	for t: Array in [["onmyoji", "t3b", Vector2(640, 900)], ["monk", "t2", Vector2(1000, 560)],
			["miko", "t3a", Vector2(1400, 440)]]:
		_sprite(page, "pad", t[2], 0.55)
		_animated(page, "tower.%s.%s.idle" % [t[0], t[1]], t[2] + Vector2(0, -4), 0.55)
	for w: Array in [["hitodama", Vector2(470, 380)], ["kitsune", Vector2(700, 720)], ["oni", Vector2(1250, 600)]]:
		var spr := _walker(page, w[0], w[1])
		spr.scale = Vector2(0.8, 0.8)
	_fog = TextureRect.new()
	_fog.texture = Assets.texture(&"map.fog")
	_fog.stretch_mode = TextureRect.STRETCH_TILE
	_fog.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_fog.size = Vector2(1920 + 1024, 1080)
	_fog.modulate = Color(1, 1, 1, 0.55)
	page.add_child(_fog)
	_label(page, "mountain pass at night: CanvasModulate, PointLight2D lanterns, scrolling fog",
			Vector2(20, 20), 22, HORIZONTAL_ALIGNMENT_LEFT, WASHI, 1200.0)
	return page


func _lantern_light(page: Node2D, pos: Vector2) -> void:
	var light := PointLight2D.new()
	light.texture = Assets.texture(&"light.point")
	light.color = Color("#ffcf7a")
	light.energy = 1.3
	light.texture_scale = 1.6
	light.position = pos
	page.add_child(light)
	var glow := _sprite_centered(page, "light.lantern", pos, 0.8)
	var add := CanvasItemMaterial.new()
	add.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	add.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	glow.material = add


# -- page 5: the battle UI ----------------------------------------------------------------
func _page_ui() -> Node2D:
	var page := Node2D.new()
	_ground(page, &"map.bamboo_grove.ground", Rect2(0, 0, 1920, 1080))
	_path(page, &"map.path.dirt", PackedVector2Array([Vector2(-40, 360), Vector2(800, 300), Vector2(1960, 420)]), 130)
	var banner := _sprite_centered(page, "ui.banner.wave", Vector2(960, 110), 1.0)
	var wave := _label(page, "第三波  Wave 3", banner.position + Vector2(-300, -40), 48, HORIZONTAL_ALIGNMENT_CENTER,
			WASHI, 600.0)
	wave.add_theme_font_override(&"font", Assets.font(&"brush"))
	for i in 3:
		_sprite_centered(page, "ui.star.on" if i < 2 else "ui.star.off", Vector2(1640 + i * 90, 70), 0.8)
	_nine(page, "ui.combo.meter", Rect2(40, 40, 360, 56))
	_nine(page, "ui.combo.fill", Rect2(40, 40, 250, 56))
	var flame := _animated_centered(page, "ui.combo.flame", Vector2(430, 50), 1.0)
	_label(page, "×2", flame.position + Vector2(40, -24), 40, HORIZONTAL_ALIGNMENT_LEFT, INK, 100.0)
	# the radial build menu around a pad
	var centre := Vector2(330, 470)
	_sprite(page, "pad", centre + Vector2(0, 30), 0.55)
	_sprite_centered(page, "ui.radial.ring", centre, 1.0)
	var towers := ["archer", "onmyoji", "monk", "miko"]
	var costs := ["60", "80", "120", "100"]
	for i in towers.size():
		var a := deg_to_rad(-90 + i * 90)
		var at := centre + Vector2(cos(a), sin(a)) * 150
		_sprite_centered(page, "ui.radial.slot" if i < 3 else "ui.radial.slot.locked", at, 1.0)
		_sprite_centered(page, "ui.radial.icon." + towers[i], at, 1.0)
		if i == 3:
			_sprite_centered(page, "ui.radial.lock", at, 1.0)
		var pill := _sprite_centered(page, "ui.radial.cost", at + Vector2(0, 60), 1.0)
		_label(page, costs[i], pill.position + Vector2(-22, -20), 26, HORIZONTAL_ALIGNMENT_CENTER, WASHI, 80.0)
	_sprite_centered(page, "ui.radial.cancel", centre, 1.0)
	# the branch choice
	for i in 2:
		var card := _sprite_centered(page, "ui.card.archer.%s" % ["t3a", "t3b"][i], Vector2(1420 + i * 300, 400), 1.0)
		_label(page, ["Tametomo", "Hamaya"][i], card.position + Vector2(-120, 74), 30, HORIZONTAL_ALIGNMENT_CENTER,
				INK, 240.0)
		_label(page, "250", card.position + Vector2(-120, 118), 26, HORIZONTAL_ALIGNMENT_CENTER, VERMILION, 240.0)
	_sprite_centered(page, "ui.card.selected", Vector2(1420, 400), 1.0)
	# the question sheet: 40 % of the height
	_nine(page, "ui.question.panel", Rect2(120, 640, 1680, 440))
	var prompt := _label(page, "電車", Vector2(760, 660), 96, HORIZONTAL_ALIGNMENT_CENTER, INK, 400.0)
	prompt.add_theme_font_override(&"font", Assets.font(&"brush"))
	var answers := ["train", "telephone", "electricity", "station"]
	var looks := ["ui.question.answer", "ui.question.answer.right", "ui.question.answer.wrong",
			"ui.question.answer.pressed"]
	for i in 4:
		var r := Rect2(220 + (i % 2) * 760, 820 + (i / 2) * 120, 720, 100)
		_nine(page, looks[i], r)
		_sprite_centered(page, "ui.question.badge." + "abcd"[i], r.position + Vector2(56, 50), 1.0)
		_label(page, answers[i], r.position + Vector2(110, 22), 36, HORIZONTAL_ALIGNMENT_LEFT, INK, 500.0)
	return page


# -- page 6: the title screen -------------------------------------------------------------
func _page_title() -> Node2D:
	var page := Node2D.new()
	var bg := Sprite2D.new()
	bg.texture = Assets.texture(&"title.background")
	bg.centered = false
	page.add_child(bg)
	_sprite_centered(page, "title.logo", Vector2(960, 240), 1.0)
	return page


# -- helpers ------------------------------------------------------------------------------
func _ground(page: Node2D, id: StringName, r: Rect2) -> void:
	var ground := TextureRect.new()
	ground.texture = Assets.texture(id)
	ground.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	ground.stretch_mode = TextureRect.STRETCH_TILE
	ground.position = r.position
	ground.size = r.size
	page.add_child(ground)


func _path(page: Node2D, id: StringName, points: PackedVector2Array, width: float) -> void:
	var line := Line2D.new()
	line.texture = Assets.texture(id)
	line.texture_mode = Line2D.LINE_TEXTURE_TILE
	line.texture_repeat = CanvasItem.TEXTURE_REPEAT_ENABLED
	line.width = width
	line.joint_mode = Line2D.LINE_JOINT_ROUND
	line.points = points
	page.add_child(line)


func _nine(page: Node2D, id: String, r: Rect2) -> NinePatchRect:
	var n := NinePatchRect.new()
	n.texture = Assets.texture(StringName(id))
	var m: Array = Assets.patch(StringName(id))
	if m.size() == 4:
		n.patch_margin_left = m[0]
		n.patch_margin_top = m[1]
		n.patch_margin_right = m[2]
		n.patch_margin_bottom = m[3]
	n.position = r.position
	n.size = r.size
	page.add_child(n)
	return n


## n shield layers as stacked rings, each smaller than the one outside it (ARCHITECTURE "Assets").
func _shield_layers(page: Node2D, centre: Vector2, n: int, outer_cracked: bool) -> void:
	for i in n:
		var id := "yokai.shield.cracked" if outer_cracked and i == 0 else "yokai.shield"
		_sprite_centered(page, id, centre, 1.0 - 0.14 * i)


func _animated(page: Node2D, id: String, ground: Vector2, s: float) -> AnimatedSprite2D:
	var spr := AnimatedSprite2D.new()
	spr.sprite_frames = Assets.frames(StringName(id))
	spr.centered = false
	spr.offset = -Assets.anchor(StringName(id))
	spr.position = ground
	spr.scale = Vector2(s, s)
	page.add_child(spr)
	spr.play(&"default")
	return spr


func _animated_centered(page: Node2D, id: String, pos: Vector2, s: float) -> AnimatedSprite2D:
	var spr := AnimatedSprite2D.new()
	spr.sprite_frames = Assets.frames(StringName(id))
	spr.position = pos
	spr.scale = Vector2(s, s)
	page.add_child(spr)
	spr.play(&"default")
	return spr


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
