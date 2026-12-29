extends GutTest
## The asset library keeps the promise of ARCHITECTURE.md "Assets": every listed id resolves to a
## real resource of the right kind, and a missing id degrades to a visible placeholder.

const TOWERS := ["archer", "onmyoji", "monk", "miko"]
const TIERS := ["t1", "t2", "t3a", "t3b"]
const YOKAI := ["kappa", "tengu", "kitsune", "hitodama", "nopperabo", "oni", "kamaitachi", "tsuchigumo"]
const MAPS := ["bamboo_grove", "mountain_pass", "castle_town"]
const PROPS := ["bamboo", "lantern", "torii", "rock", "house", "bridge", "pine", "grass"]
# the shop catalogue's shrine.<upgrade> ids, then the rituals
const SHRINE_UPGRADES := ["torii", "lanterns", "komainu", "sakura"]
const RITUALS := ["ema", "omikuji", "saisen"]
# catalogue ids of DESIGN.md "The shrine: charms and offerings"
const CHARMS := ["omamori.yakuyoke", "omamori.hissho", "omamori.gakugyo", "ofuda", "shimenawa", "morijio", "omiki"]
const FX := ["hit", "shatter", "ink", "lightning", "frost", "fire", "stun", "heal"]
const FX_SOFT := ["smoke", "spark"]
const SHADERS := ["palette", "washi", "flash", "dissolve"]
# frames an animation has, by the last part of its id
const FRAME_COUNTS := {"walk": Vector2i(4, 8), "idle": Vector2i(2, 4)}


## ARCHITECTURE.md's list with its placeholders filled in, as {id: type}.
func expected() -> Dictionary:
	var ids := {}
	for t in TOWERS:
		for tier in TIERS:
			ids["tower.%s.%s" % [t, tier]] = "texture"
			ids["tower.%s.%s.idle" % [t, tier]] = "frames"
	for id in ["tower.ruins", "pad", "pad.locked", "yokai.shield", "yokai.shield.cracked", "yokai.gold",
			"shrine.base", "map.path.dirt", "map.path.stone", "map.fog", "light.point", "light.lantern",
			"title.background", "title.logo"]:
		ids[id] = "texture"
	for k in YOKAI:
		ids["yokai.%s.walk" % k] = "frames"
		ids["yokai.%s.hurt" % k] = "texture"
		ids["yokai.%s.death" % k] = "texture"
	for p in ["arrow", "talisman", "bell", "light"]:
		ids["projectile." + p] = "texture"
	for f in FX + FX_SOFT:
		ids["fx." + f] = "texture"
	for m in MAPS:
		ids["map.%s.ground" % m] = "texture"
	for p in PROPS:
		ids["map.prop." + p] = "texture"
	for u in SHRINE_UPGRADES + RITUALS:
		ids["shrine." + u] = "texture"
	for u in ["panel", "panel.dark", "button", "button.pressed", "button.secondary", "button.disabled",
			"icon.spirit", "icon.life", "icon.bamboo", "icon.combo",
			"question.panel", "question.answer", "question.answer.pressed", "question.answer.right",
			"question.answer.wrong", "radial.ring", "radial.slot", "radial.slot.locked", "radial.lock",
			"radial.cost", "radial.cancel", "card.frame", "card.selected", "combo.meter", "combo.fill",
			"banner.wave", "star.on", "star.off"]:
		ids["ui." + u] = "texture"
	for letter in ["a", "b", "c", "d"]:
		ids["ui.question.badge." + letter] = "texture"
	for t in TOWERS:
		ids["ui.radial.icon." + t] = "texture"
		for tier in ["t2", "t3a", "t3b"]:
			ids["ui.card.%s.%s" % [t, tier]] = "texture"
	ids["ui.combo.flame"] = "frames"
	for c in CHARMS:
		ids["charm." + c] = "texture"
	ids["font.ui"] = "font"
	ids["font.brush"] = "font"
	ids["font.latin"] = "font"
	ids["music.battle"] = "sound"
	ids["music.shrine"] = "sound"
	for s in SHADERS:
		ids["shader." + s] = "shader"
	return ids


func test_every_architecture_id_is_in_the_manifest_with_its_type() -> void:
	var want := expected()
	for id: String in want:
		assert_true(Assets.has(StringName(id)), "%s is in the manifest" % id)
		assert_eq(Assets.entry(StringName(id)).get("type", ""), want[id], "%s is a %s" % [id, want[id]])


func test_the_literal_ids_written_in_architecture_are_all_expected() -> void:
	# Catches ARCHITECTURE.md growing an id this test (and the manifest) does not know yet.
	var text := FileAccess.get_file_as_string("res://ARCHITECTURE.md")
	var section := text.substr(text.find("## Assets"))
	section = section.substr(0, section.find("\n## ", 4))
	var want := expected()
	var re := RegEx.create_from_string("`([a-z][a-z0-9_.|]*)`")
	var seen := 0
	for m in re.search_all(section):
		for id in _expand(m.get_string(1)):
			seen += 1
			var known := want.has(id) or want.has("shader." + id)
			assert_true(known, "ARCHITECTURE.md lists %s" % id)
	assert_gt(seen, 20, "the Assets section was found and read")


func _expand(spec: String) -> PackedStringArray:
	# "projectile.arrow|talisman" -> projectile.arrow, projectile.talisman;
	# "map.path.dirt|stone" -> map.path.dirt, map.path.stone (the alternatives replace the last part)
	var parts := spec.split("|")
	var first := parts[0]
	var prefix := first.substr(0, first.rfind(".") + 1) if first.contains(".") else ""
	var out := PackedStringArray([first])
	for i in range(1, parts.size()):
		out.append(prefix + parts[i])
	return out


func test_every_manifest_path_exists_and_loads_as_its_type() -> void:
	for id in Assets.ids():
		var paths := Assets.paths(StringName(id))
		assert_gt(paths.size(), 0, "%s names a file" % id)
		for p in paths:
			assert_true(ResourceLoader.exists(p), "%s: %s exists" % [id, p])


func test_ids_resolve_without_placeholders() -> void:
	for id: String in expected():
		var sid := StringName(id)
		match Assets.entry(sid).get("type", ""):
			"texture":
				assert_true(Assets.texture(sid) is Texture2D, id)
			"frames":
				var n := Assets.frames(sid).get_frame_count(&"default")
				var span: Vector2i = FRAME_COUNTS.get(id.get_extension(), Vector2i(2, 8))
				assert_between(n, span.x, span.y, "%s has %d-%d frames" % [id, span.x, span.y])
			"sound":
				assert_true(Assets.sound(sid) is AudioStreamOggVorbis, id)
			"font":
				assert_true(Assets.font(StringName(id.trim_prefix("font."))) is FontFile, id)
			"shader":
				assert_true(Assets.shader(StringName(id.trim_prefix("shader."))) is Shader, id)
		assert_false(Assets.missing.has(sid), "%s needed no placeholder" % id)


func test_music_loops() -> void:
	for id in [&"music.battle", &"music.shrine"]:
		assert_true((Assets.sound(id) as AudioStreamOggVorbis).loop, "%s loops" % id)


func test_a_missing_id_gives_a_magenta_placeholder_and_is_recorded_once() -> void:
	var id := &"tower.does_not_exist"
	var tex := Assets.texture(id)
	assert_not_null(tex)
	assert_eq(tex.get_image().get_pixel(4, 4), Color(1, 0, 1), "placeholder is magenta")
	Assets.texture(id)
	assert_eq(Assets.missing.keys().count(id), 1, "logged once")
	assert_true(Assets.sound(&"sfx.does_not_exist") is AudioStreamWAV, "missing sound beeps")
	assert_eq(Assets.frames(&"yokai.nobody.walk").get_frame_count(&"default"), 1)


func test_anchors_put_sprites_on_their_feet() -> void:
	for id: String in expected():
		if not (id.begins_with("tower.") or id.begins_with("yokai.") and id.get_extension() in ["walk", "hurt", "death"]):
			continue
		var a := Assets.anchor(StringName(id))
		var size := _size(id)
		assert_true(a.y > size.y * 0.75 and a.y <= size.y, "%s anchor is near the bottom" % id)


func test_hurt_and_death_swap_in_place_of_the_walk() -> void:
	for k in YOKAI:
		var walk := StringName("yokai.%s.walk" % k)
		for pose in ["hurt", "death"]:
			var id := "yokai.%s.%s" % [k, pose]
			assert_eq(Assets.anchor(StringName(id)), Assets.anchor(walk), "%s stands where the walk does" % id)
			assert_eq(_size(id), _size(String(walk)), "%s has the walk's canvas" % id)


func test_tower_idle_starts_on_the_still_sprite() -> void:
	# A scene can show the texture first and start the idle loop later without a jump.
	for t in TOWERS:
		for tier in TIERS:
			var still := "tower.%s.%s" % [t, tier]
			var idle := still + ".idle"
			assert_eq(Assets.paths(StringName(idle))[0], Assets.paths(StringName(still))[0], idle)
			assert_eq(Assets.anchor(StringName(idle)), Assets.anchor(StringName(still)), idle)


func _size(id: String) -> Vector2:
	if Assets.entry(StringName(id)).get("type", "") == "frames":
		return Assets.frames(StringName(id)).get_frame_texture(&"default", 0).get_size()
	return Assets.texture(StringName(id)).get_size()


func test_fonts_show_kana_czech_and_the_kanji_of_the_design() -> void:
	var ui := Assets.font(&"ui")
	var brush := Assets.font(&"brush")
	for c in range(0x3041, 0x3097):
		assert_true(_shows(ui, c), "ui font has %s" % String.chr(c))
	for c in range(0x30A1, 0x30FB):
		assert_true(_shows(ui, c), "ui font has %s" % String.chr(c))
	var text := FileAccess.get_file_as_string("res://DESIGN.md")
	for i in text.length():
		var c := text.unicode_at(i)
		if c >= 0x4E00 and c <= 0x9FFF:
			assert_true(_shows(ui, c), "ui font has %s" % String.chr(c))
			assert_true(_shows(brush, c), "brush font shows %s" % String.chr(c))
	for c in "čďěňřšťůžČĎĚŇŘŠŤŮŽáéíóúý":
		assert_true(_shows(ui, c.unicode_at(0)), "ui font shows %s" % c)


## Whether a font or one of its fallbacks draws a character.
func _shows(f: Font, c: int) -> bool:
	if f.has_char(c):
		return true
	for fb: Font in f.fallbacks:
		if _shows(fb, c):
			return true
	return false


func test_particle_scenes_use_cpu_particles_only() -> void:
	# GPUParticles2D needs more than the Compatibility renderer gives on web and old phones.
	for name in FX + ["gold"]:
		var id := StringName("particles." + name)
		assert_true(Assets.has(id), "%s exists" % id)
		var node := Assets.scene(id).instantiate()
		var cpu := node.find_children("*", "CPUParticles2D", true, false)
		var gpu := node.find_children("*", "GPUParticles2D", true, false)
		assert_gt(cpu.size(), 0, "%s emits" % id)
		assert_eq(gpu.size(), 0, "%s has no GPU particles" % id)
		node.free()


func test_particle_roots_take_one_shot_and_the_shatter_a_glyph() -> void:
	for name in FX + ["gold"]:
		var node := Assets.scene(StringName("particles." + name)).instantiate()
		assert_true("one_shot" in node, "particles.%s has one_shot" % name)
		node.free()
	var shatter := Assets.scene(&"particles.shatter").instantiate()
	assert_true("glyph" in shatter, "the shatter takes the kanji to throw")
	shatter.free()


func test_nine_patches_leave_a_middle_to_stretch() -> void:
	for id in Assets.ids():
		var m := Assets.patch(StringName(id))
		if m.is_empty():
			continue
		assert_eq(m.size(), 4, "%s has four margins" % id)
		var size := Assets.texture(StringName(id)).get_size()
		assert_lt(m[0] + m[2], size.x, "%s: left and right margins fit" % id)
		assert_lt(m[1] + m[3], size.y, "%s: top and bottom margins fit" % id)


func test_repeating_textures_tile_without_a_seam() -> void:
	# Grounds, paths and fog are drawn tiled; a seam would show as a line every tile.
	for id in Assets.ids():
		if not Assets.entry(StringName(id)).get("repeat", false):
			continue
		var img := Assets.texture(StringName(id)).get_image()
		var w := img.get_width()
		var h := img.get_height()
		var across := 0.0
		var inside := 0.0
		for y in range(0, h, 4):
			across += _diff(img.get_pixel(w - 1, y), img.get_pixel(0, y))
			inside += _diff(img.get_pixel(w / 2 - 1, y), img.get_pixel(w / 2, y))
		assert_lt(across, inside * 2.0 + 1.0, "%s wraps left to right like any other column" % id)
		if id.begins_with("map.path."):
			continue  # a path strip tiles along its length only
		across = 0.0
		inside = 0.0
		for x in range(0, w, 4):
			across += _diff(img.get_pixel(x, h - 1), img.get_pixel(x, 0))
			inside += _diff(img.get_pixel(x, h / 2 - 1), img.get_pixel(x, h / 2))
		assert_lt(across, inside * 2.0 + 1.0, "%s wraps top to bottom like any other row" % id)


func _diff(a: Color, b: Color) -> float:
	return absf(a.r - b.r) + absf(a.g - b.g) + absf(a.b - b.b) + absf(a.a - b.a)


func test_the_point_light_is_white_and_fades_to_nothing() -> void:
	var img := Assets.texture(&"light.point").get_image()
	var c := img.get_pixel(img.get_width() / 2, img.get_height() / 2)
	assert_gt(c.a, 0.95, "full at the centre")
	assert_gt(minf(c.r, minf(c.g, c.b)), 0.98, "white, so PointLight2D.color sets the hue")
	assert_eq(img.get_pixel(0, img.get_height() / 2).a, 0.0, "nothing at the rim")
