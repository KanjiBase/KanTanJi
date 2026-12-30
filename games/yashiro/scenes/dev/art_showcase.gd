extends Node2D
## Every asset on one board, for Movie Maker frames and for judging the style:
##   godot --path games/yashiro --write-movie shots/showcase.png --fixed-fps 30 --quit-after 90 \
##         res://scenes/dev/art_showcase.tscn
## Each page shows for 45 frames in turn: 1 towers and yokai, 2 world, UI and effects, 3 a battle
## board at the size a phone shows it, 4 the night map with its lights and fog, 5 the battle UI,
## 6 the title screen; then the art added after the first play test: 7 every yokai with its
## shield rings and the new poses, 8 the summer festival at night, 9 the snowy temple, 10
## Rashomon in the rain, 11 the new HUD pieces and tower attacks, 12 the charm shelf, 13 the
## title's parallax layers. Pass `-- page=<n>` to hold one page.

const PAGE_FRAMES := 45
const TOWERS := ["archer", "onmyoji", "monk", "miko"]
const TIERS := ["t1", "t2", "t3a", "t3b"]
const YOKAI := ["kappa", "tengu", "kitsune", "hitodama", "nopperabo", "kamaitachi", "oni", "tsuchigumo"]
const ALL_YOKAI := ["kappa", "tengu", "kitsune", "hitodama", "nopperabo", "kamaitachi", "yurei", "rokurokubi",
		"karakasa", "kumo", "nurikabe", "oni", "tsuchigumo", "jorogumo"]
const CHARMS := ["omamori.yakuyoke", "omamori.hissho", "omamori.gakugyo", "ofuda", "shimenawa", "morijio", "omiki",
		"suzu", "kaeshi_fuda", "kitsune_men"]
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
## overlays that scroll: [TextureRect, velocity in px per frame, wrap size]
var _scrolling: Array = []
## the title layers, drifting at different speeds
var _parallax: Array[Sprite2D] = []


func _ready() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("page="):
			_held = int(arg.substr(5))
	var bg := ColorRect.new()
	bg.color = WASHI
	bg.size = Vector2(1920, 1080)
	add_child(bg)
	_pages = [_page_one(), _page_two(), _page_board(), _page_night(), _page_ui(), _page_title(), _page_yokai(),
			_page_festival(), _page_snow(), _page_rashomon(), _page_hud(), _page_shelf(), _page_parallax()]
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
	for sc: Array in _scrolling:
		var rect: TextureRect = sc[0]
		var v: Vector2 = sc[1]
		var wrap: float = sc[2]
		rect.position = Vector2(-wrap + fposmod(v.x * _frame, wrap), -wrap + fposmod(v.y * _frame, wrap))
	for i in _parallax.size():
		_parallax[i].position.x = -240.0 + sin(_frame / 40.0) * 60.0 * (i + 1) / 4.0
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
			_rings(page, "kappa", pos, 1.0, 1, false)
		if YOKAI[i] == "kitsune":
			_rings(page, "kitsune", pos, 1.0, 1, true)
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
			_rings(page, "kappa", w[1], 0.8, 2, false)
		if w[0] == "oni":
			_rings(page, "oni", w[1], 0.8, 3, true)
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


# -- page 7: every yokai with its shield rings, and the new poses ---------------------------
func _page_yokai() -> Node2D:
	var page := Node2D.new()
	_ground(page, &"map.castle_town.ground", Rect2(0, 0, 1920, 1080))
	_title(page, "妖怪", "shield rings on each body · new yokai · strike and hop")
	for i in ALL_YOKAI.size():
		var k: String = ALL_YOKAI[i]
		var big: bool = k in ["oni", "tsuchigumo", "jorogumo"]
		var at := Vector2(130 + (i % 7) * 270, 330 + (i / 7) * 330)
		if big:
			at.y += 40
		_walker(page, k, at)
		_rings(page, k, at, 1.0, 3 if big else 2, big)
		_label(page, k, at + Vector2(-70, 14), 22, HORIZONTAL_ALIGNMENT_CENTER, WASHI)
	var row := ["yurei", "rokurokubi", "karakasa", "nurikabe", "jorogumo", "kumo"]
	for i in row.size():
		var x := 80 + i * 150
		for j in 2:
			var pose: String = ["hurt", "death"][j]
			_sprite(page, "yokai.%s.%s" % [row[i], pose], Vector2(x + j * 64, 1060), 0.5)
	_once_looped(_animated(page, "yokai.rokurokubi.strike", Vector2(1150, 1066), 0.9))
	_once_looped(_animated(page, "yokai.karakasa.hop", Vector2(1650, 1050), 1.0))
	_label(page, "strike", Vector2(1080, 1030), 22, HORIZONTAL_ALIGNMENT_LEFT, WASHI)
	_label(page, "hop", Vector2(1720, 1030), 22, HORIZONTAL_ALIGNMENT_LEFT, WASHI)
	return page


# -- page 8: the summer festival at night ---------------------------------------------------
func _page_festival() -> Node2D:
	var page := Node2D.new()
	_ground(page, &"map.festival_night.ground", Rect2(0, 0, 1920, 1080))
	_path(page, &"map.path.dirt", PackedVector2Array([Vector2(-40, 640), Vector2(700, 600), Vector2(1200, 720),
			Vector2(1960, 660)]), 130)
	_path(page, &"map.path.dirt", PackedVector2Array([Vector2(-40, 920), Vector2(900, 960), Vector2(1960, 900)]), 130)
	var dark := CanvasModulate.new()
	dark.color = Color("#6a6aa0")
	page.add_child(dark)
	var props := [["map.prop.yagura", Vector2(960, 470), 0.8], ["map.prop.stall", Vector2(330, 470), 0.75],
			["map.prop.stall", Vector2(1560, 480), 0.75], ["map.prop.lantern_string", Vector2(560, 560), 0.7],
			["map.prop.lantern_string", Vector2(1330, 570), 0.7], ["map.prop.chochin", Vector2(140, 820), 0.7],
			["map.prop.chochin", Vector2(1800, 820), 0.7], ["map.prop.chochin", Vector2(1080, 850), 0.6]]
	for p: Array in props:
		_lit_prop(page, p[0], p[1], p[2])
	for t: Array in [["archer", "t3a", Vector2(560, 820)], ["miko", "t2", Vector2(1400, 830)]]:
		_sprite(page, "pad", t[2], 0.55)
		_once_looped(_animated(page, "tower.%s.%s.attack" % [t[0], t[1]], t[2] + Vector2(0, -4), 0.55))
	for w: Array in [["karakasa", Vector2(260, 640)], ["nopperabo", Vector2(820, 615)], ["kitsune", Vector2(1250, 725)]]:
		var spr := _walker(page, w[0], w[1])
		spr.scale = Vector2(0.8, 0.8)
		_rings(page, w[0], w[1], 0.8, 1, false)
	var tag := _nine(page, "ui.label.new", Rect2(730, 470, 180, 56))
	_label(page, "New word", tag.position + Vector2(20, 8), 24, HORIZONTAL_ALIGNMENT_CENTER, INK, 140.0)
	var fw := Assets.scene(&"particles.fireworks").instantiate() as Node2D
	fw.position = Vector2(960, 440)
	page.add_child(fw)
	_label(page, "summer festival: night tint, prop lights, fireworks, tower attacks", Vector2(20, 20), 22,
			HORIZONTAL_ALIGNMENT_LEFT, WASHI, 1200.0)
	return page


# -- page 9: the snowy temple ---------------------------------------------------------------
func _page_snow() -> Node2D:
	var page := Node2D.new()
	_ground(page, &"map.snow_temple.ground", Rect2(0, 0, 1920, 1080))
	_water(page, Rect2(1300, 780, 620, 300))
	_path(page, &"map.path.snow", PackedVector2Array([Vector2(-40, 700), Vector2(600, 640), Vector2(1100, 760),
			Vector2(1960, 620)]), 130)
	var tint := CanvasModulate.new()
	tint.color = Color("#dfe8f2")
	page.add_child(tint)
	_sprite(page, "map.prop.bridge", Vector2(1610, 900), 0.8)
	for p: Array in [["map.prop.ice", Vector2(420, 664), 0.8], ["map.prop.ice", Vector2(1180, 730), 0.7]]:
		_sprite(page, p[0], p[1], p[2])
	_sprite(page, "map.prop.snow_temple", Vector2(960, 520), 0.85)
	for p: Array in [["map.prop.toro_snow", Vector2(700, 540), 0.8], ["map.prop.toro_snow", Vector2(1220, 540), 0.8]]:
		_lit_prop(page, p[0], p[1], p[2])
	for x: int in [120, 300, 1500, 1720]:
		var pine := _animated(page, "map.prop.pine_snow.sway", Vector2(x, 480 + (x % 3) * 20), 0.85)
		pine.frame = x % 4
	for t: Array in [["onmyoji", "t3b", Vector2(620, 920)], ["monk", "t2", Vector2(1000, 960)]]:
		_sprite(page, "pad", t[2], 0.55)
		_once_looped(_animated(page, "tower.%s.%s.attack" % [t[0], t[1]], t[2] + Vector2(0, -4), 0.55))
	for w: Array in [["yurei", Vector2(300, 680)], ["nurikabe", Vector2(820, 690)], ["hitodama", Vector2(1420, 670)]]:
		var spr := _walker(page, w[0], w[1])
		spr.scale = Vector2(0.8, 0.8)
		_rings(page, w[0], w[1], 0.8, 2, false)
	_weather(page, &"weather.snow", Vector2(0.4, 1.6), 0.7)
	var snow := Assets.scene(&"particles.snow").instantiate() as Node2D
	snow.position = Vector2(960, -20)
	page.add_child(snow)
	_label(page, "snowy temple: snow path, ice, swaying pines, water, blizzard overlay", Vector2(20, 20), 22,
			HORIZONTAL_ALIGNMENT_LEFT, INK, 1200.0)
	return page


# -- page 10: Rashomon in the rain ----------------------------------------------------------
func _page_rashomon() -> Node2D:
	var page := Node2D.new()
	_ground(page, &"map.rashomon.ground", Rect2(0, 0, 1920, 1080))
	_path(page, &"map.path.stone", PackedVector2Array([Vector2(-40, 760), Vector2(700, 720), Vector2(1200, 820),
			Vector2(1960, 760)]), 130)
	var tint := CanvasModulate.new()
	tint.color = Color("#8a8a9a")
	page.add_child(tint)
	for i in 6:
		_sprite(page, "map.prop.flight", Vector2(200 + i * 300, 260 + sin(i) * 40), 0.8)
	_sprite(page, "map.prop.gate_rashomon", Vector2(960, 640), 0.9)
	for p: Array in [["map.prop.wall", Vector2(330, 620), 0.8], ["map.prop.wall", Vector2(1600, 630), 0.8],
			["map.prop.dead_tree", Vector2(120, 580), 0.8], ["map.prop.dead_tree", Vector2(1810, 600), 0.75],
			["map.prop.crow", Vector2(560, 920), 0.9], ["map.prop.crow", Vector2(1500, 980), 0.8]]:
		_sprite(page, p[0], p[1], p[2])
	for w: Array in [["kumo", Vector2(300, 740)], ["kumo", Vector2(390, 770)], ["jorogumo", Vector2(560, 770)],
			["oni", Vector2(1420, 810)]]:
		var spr := _walker(page, w[0], w[1])
		spr.scale = Vector2(0.85, 0.85)
		var layers := 3 if w[0] == "oni" else (2 if w[0] == "jorogumo" else 0)
		_rings(page, w[0], w[1], 0.85, layers, w[0] == "oni")
	_once_looped(_animated(page, "yokai.rokurokubi.strike", Vector2(980, 900), 0.8))
	_sprite(page, "pad", Vector2(1180, 1000), 0.55)
	_sprite(page, "tower.archer.t2", Vector2(1180, 996), 0.55)
	_health(page, Vector2(1180, 850), 0.4, true)
	_sprite_centered(page, "ui.threat", Vector2(1180, 800), 0.7)
	_weather(page, &"weather.rain", Vector2(-3.0, 24.0), 0.55)
	var rain := Assets.scene(&"particles.rain").instantiate() as Node2D
	rain.position = Vector2(960, -20)
	page.add_child(rain)
	_label(page, "Rashomon: the gate, flying-route markers, jorogumo and kumo, a rokurokubi strike, rain",
			Vector2(20, 20), 22, HORIZONTAL_ALIGNMENT_LEFT, WASHI, 1400.0)
	return page


# -- page 11: the new HUD pieces and every tower's attack -----------------------------------
func _page_hud() -> Node2D:
	var page := Node2D.new()
	_title(page, "社 Yashiro", "focus · cooldown · threat · damage types · info card · start wave")
	for i in 3:
		_sprite_centered(page, "ui.focus.on" if i < 2 else "ui.focus.off", Vector2(70 + i * 72, 170), 1.0)
	_label(page, "集中 2/3", Vector2(270, 148), 30, HORIZONTAL_ALIGNMENT_LEFT)
	var ring := TextureProgressBar.new()
	ring.texture_progress = Assets.texture(&"ui.cooldown")
	ring.texture_under = Assets.texture(&"ui.cooldown")
	ring.tint_under = Color(1, 1, 1, 0.25)
	ring.fill_mode = TextureProgressBar.FILL_CLOCKWISE
	ring.value = 62
	ring.position = Vector2(470, 106)
	page.add_child(ring)
	_sprite_centered(page, "ui.radial.icon.onmyoji", Vector2(534, 170), 0.8)
	_sprite_centered(page, "ui.threat", Vector2(720, 170), 1.0)
	for i in 3:
		_sprite_centered(page, "ui.damage." + ["physical", "spirit", "area"][i], Vector2(840 + i * 80, 170), 1.0)
	_sprite(page, "tower.monk.t2", Vector2(160, 540), 0.8)
	_health(page, Vector2(160, 330), 0.7, false)
	_sprite(page, "tower.archer.t3b", Vector2(400, 540), 0.8)
	_health(page, Vector2(400, 330), 0.3, true)
	var card := _nine(page, "ui.card.info", Rect2(560, 250, 360, 320))
	_label(page, "Kappa 河童", card.position + Vector2(20, 14), 28, HORIZONTAL_ALIGNMENT_LEFT, WASHI, 260.0)
	var line := _label(page, "A slow river imp. Takes half the spirit damage.", card.position + Vector2(30, 92), 20,
			HORIZONTAL_ALIGNMENT_LEFT, INK, 300.0)
	line.autowrap_mode = TextServer.AUTOWRAP_WORD
	line.size.y = 70
	_sprite_centered(page, "ui.damage.physical", card.position + Vector2(70, 240), 0.8)
	_label(page, "100 %", card.position + Vector2(100, 222), 22, HORIZONTAL_ALIGNMENT_LEFT, INK, 100.0)
	_sprite_centered(page, "ui.damage.spirit", card.position + Vector2(210, 240), 0.8)
	_label(page, "50 %", card.position + Vector2(240, 222), 22, HORIZONTAL_ALIGNMENT_LEFT, INK, 100.0)
	var start := _nine(page, "ui.button.start_wave", Rect2(1070, 120, 400, 128))
	_label(page, "Start wave", start.position + Vector2(140, 30), 40, HORIZONTAL_ALIGNMENT_LEFT, WASHI, 300.0)
	var pressed := _nine(page, "ui.button.start_wave.pressed", Rect2(1490, 120, 410, 128))
	_label(page, "Spustit vlnu", pressed.position + Vector2(136, 38), 36, HORIZONTAL_ALIGNMENT_LEFT, WASHI, 300.0)
	var tag := _nine(page, "ui.label.new", Rect2(1000, 330, 200, 56))
	_label(page, "Nové slovo", tag.position + Vector2(20, 8), 24, HORIZONTAL_ALIGNMENT_CENTER, INK, 160.0)
	var strip := ColorRect.new()
	strip.color = Color("#c9d6a8")
	strip.position = Vector2(0, 600)
	strip.size = Vector2(1920, 480)
	page.add_child(strip)
	for r in TOWERS.size():
		for c in TIERS.size():
			var at := Vector2(130 + (r * 4 + c) * 112, 820 + (c % 2) * 220)
			_once_looped(_animated(page, "tower.%s.%s.attack" % [TOWERS[r], TIERS[c]], at, 0.55))
	_label(page, "tower attacks (each plays once; replayed here)", Vector2(20, 610), 20, HORIZONTAL_ALIGNMENT_LEFT,
			INK, 700.0)
	return page


# -- page 12: the charm shelf ---------------------------------------------------------------
func _page_shelf() -> Node2D:
	var page := Node2D.new()
	var bg := ColorRect.new()
	bg.color = INDIGO
	bg.size = Vector2(1920, 1080)
	page.add_child(bg)
	var shelf := Sprite2D.new()
	shelf.texture = Assets.texture(&"shrine.shelf")
	shelf.centered = false
	var k := 1080.0 / shelf.texture.get_height()
	shelf.scale = Vector2(k, k)
	shelf.position = Vector2((1920.0 - shelf.texture.get_width() * k) / 2.0, 0)
	page.add_child(shelf)
	var n := 0
	for board: Rect2 in Assets.shelves(&"shrine.shelf"):
		for i in 5:
			if n >= CHARMS.size():
				break
			var x := board.position.x + board.size.x * (i + 0.5) / 5.0
			_sprite(page, "charm." + CHARMS[n], shelf.position + Vector2(x, board.position.y) * k, 0.95 * k)
			n += 1
	return page


# -- page 13: the title's parallax ----------------------------------------------------------
func _page_parallax() -> Node2D:
	var page := Node2D.new()
	for i in 4:
		var layer := Sprite2D.new()
		layer.texture = Assets.texture(StringName("title.layer.%d" % i))
		layer.centered = false
		layer.position = Vector2(-240, 0)
		page.add_child(layer)
		_parallax.append(layer)
	_sprite_centered(page, "title.logo", Vector2(960, 240), 1.0)
	return page


## n shield rings around a yokai at its own centre and radius (ARCHITECTURE "Assets", shields).
func _rings(page: Node2D, kind: String, ground: Vector2, s: float, n: int, outer_cracked: bool) -> void:
	var walk := StringName("yokai.%s.walk" % kind)
	var centre := ground + (Assets.shield_center(walk) - Assets.anchor(walk)) * s
	var k := Assets.shield_radius(walk) / Assets.shield_radius(&"yokai.shield") * s
	for i in n:
		var id := "yokai.shield.cracked" if outer_cracked and i == 0 else "yokai.shield"
		_sprite_centered(page, id, centre, k * (1.0 - 0.14 * i))


## A prop with a night light on each of its lights (manifest "lights").
func _lit_prop(page: Node2D, id: String, ground: Vector2, s: float) -> void:
	_sprite(page, id, ground, s)
	for p: Vector2 in Assets.lights(StringName(id)):
		_lantern_light(page, ground + (p - Assets.anchor(StringName(id))) * s)


## A tower's health bar centred at pos: the track, and the fill at the share left.
func _health(page: Node2D, pos: Vector2, share: float, danger: bool) -> void:
	var r := Rect2(pos - Vector2(48, 13), Vector2(96, 26))
	_nine(page, "ui.health.back", r)
	var fill := "ui.health.danger" if danger else "ui.health.fill"
	_nine(page, fill, Rect2(r.position, Vector2(maxf(28.0, 96.0 * share), 26)))


## The animated water tile laid over a rectangle.
func _water(page: Node2D, r: Rect2) -> void:
	var holder := Control.new()
	holder.clip_contents = true
	holder.position = r.position
	holder.size = r.size
	page.add_child(holder)
	var sf := Assets.frames(&"map.water")
	var tile := sf.get_frame_texture(&"default", 0).get_size()
	for y in int(ceil(r.size.y / tile.y)):
		for x in int(ceil(r.size.x / tile.x)):
			var a := AnimatedSprite2D.new()
			a.sprite_frames = sf
			a.centered = false
			a.position = Vector2(x * tile.x, y * tile.y)
			holder.add_child(a)
			a.play(&"default")


## A weather overlay tiling the screen, scrolled by velocity (px per frame).
func _weather(page: Node2D, id: StringName, velocity: Vector2, alpha: float) -> void:
	var rect := TextureRect.new()
	rect.texture = Assets.texture(id)
	rect.stretch_mode = TextureRect.STRETCH_TILE
	rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	var wrap := rect.texture.get_size().x
	rect.size = Vector2(1920 + wrap * 2, 1080 + wrap * 2)
	rect.modulate = Color(1, 1, 1, alpha)
	rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	page.add_child(rect)
	_scrolling.append([rect, velocity, wrap])


## Replays an animation that plays once, after a short rest, so the showcase keeps showing it.
func _once_looped(spr: AnimatedSprite2D) -> void:
	spr.animation_finished.connect(func() -> void:
		await get_tree().create_timer(0.4).timeout
		spr.play(&"default"))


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
