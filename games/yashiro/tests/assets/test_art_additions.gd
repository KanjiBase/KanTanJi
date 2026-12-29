extends GutTest
## The art added after the first play test keeps its promises (ARCHITECTURE.md "Assets"): shield
## rings sit around each yokai's body, attacks and sways start where the still sprite is, the
## title layers cover a wide phone, charms are large enough for the shelf, and lights and shelf
## boards lie inside their pictures.

const YOKAI := ["kappa", "tengu", "kitsune", "hitodama", "nopperabo", "oni", "kamaitachi", "tsuchigumo",
		"yurei", "rokurokubi", "karakasa", "nurikabe", "jorogumo", "kumo"]
const TOWERS := ["archer", "onmyoji", "monk", "miko"]
const TIERS := ["t1", "t2", "t3a", "t3b"]
const CHARMS := ["omamori.yakuyoke", "omamori.hissho", "omamori.gakugyo", "ofuda", "shimenawa", "morijio", "omiki",
		"suzu", "kaeshi_fuda", "kitsune_men"]
## alpha above which a pixel counts as the yokai's body (ground shadows and glows are fainter)
const SOLID := 0.5


func test_every_yokai_has_its_shield_centred_on_its_body() -> void:
	# The owner saw rings at a fixed height, off the body of tall and wide yokai. Each kind now
	# names its own centre and radius; both must fit the drawn silhouette.
	for k: String in YOKAI:
		var id := StringName("yokai.%s.walk" % k)
		var body := _body_rect(Assets.frames(id).get_frame_texture(&"default", 0).get_image())
		var centre := Assets.shield_center(id)
		var r := Assets.shield_radius(id)
		assert_true(body.grow(1.0).has_point(centre), "%s: the shield centre %s is on the body %s" % [k, centre, body])
		var off := (centre - body.get_center()).abs()
		assert_lt(off.x, body.size.x * 0.25 + 4.0, "%s: the rings are centred across the body" % k)
		assert_lt(off.y, body.size.y * 0.25 + 4.0, "%s: the rings are centred up the body" % k)
		var longest := maxf(body.size.x, body.size.y)
		assert_between(r, longest * 0.35, longest * 0.8, "%s: the ring's radius %.0f fits a body %.0f long" % [k, r, longest])


func test_the_ring_art_names_its_own_radius() -> void:
	var r := Assets.shield_radius(&"yokai.shield")
	var size := Assets.texture(&"yokai.shield").get_size()
	assert_gt(r, size.x * 0.35, "the ring fills most of its texture")
	assert_lt(r, size.x * 0.5, "the ring stays inside its texture")
	assert_eq(Assets.shield_radius(&"yokai.shield.cracked"), r, "the cracked ring is the same size")
	assert_eq(Assets.shield_radius(&"tower.archer.t1"), 0.0, "an id without a shield has radius 0")
	assert_eq(Assets.shield_center(&"tower.archer.t1"), Vector2.ZERO, "and no centre")


func test_a_tower_attack_plays_once_on_the_still_sprite_canvas() -> void:
	for t: String in TOWERS:
		for tier: String in TIERS:
			var still := StringName("tower.%s.%s" % [t, tier])
			var attack := StringName("tower.%s.%s.attack" % [t, tier])
			var sf := Assets.frames(attack)
			assert_false(sf.get_animation_loop(&"default"), "%s plays once" % attack)
			assert_eq(Assets.anchor(attack), Assets.anchor(still), "%s stands where the tower does" % attack)
			assert_eq(sf.get_frame_texture(&"default", 0).get_size(), Assets.texture(still).get_size(),
					"%s has the tower's canvas" % attack)


func test_a_sway_starts_on_the_still_prop() -> void:
	for p: String in ["bamboo", "pine", "pine_snow"]:
		var still := StringName("map.prop." + p)
		var sway := StringName("map.prop.%s.sway" % p)
		assert_eq(Assets.paths(sway)[0], Assets.paths(still)[0], "%s frame 0 is the still prop" % sway)
		assert_eq(Assets.anchor(sway), Assets.anchor(still), "%s stands where the prop does" % sway)


func test_the_extra_yokai_poses_stand_on_their_feet() -> void:
	for id: StringName in [&"yokai.rokurokubi.strike", &"yokai.karakasa.hop"]:
		var tex := Assets.frames(id).get_frame_texture(&"default", 0)
		var a := Assets.anchor(id)
		assert_true(a.y > tex.get_size().y * 0.75 and a.y <= tex.get_size().y, "%s anchor is near the bottom" % id)
		assert_false(Assets.frames(id).get_animation_loop(&"default"), "%s plays once" % id)


func test_the_strike_reaches_far_from_the_feet() -> void:
	# The rokurokubi strikes a tower from range: its head must travel well beyond the walk's body.
	var img := Assets.frames(&"yokai.rokurokubi.strike").get_frame_texture(&"default", 2).get_image()
	var body := _body_rect(img)
	var feet := Assets.anchor(&"yokai.rokurokubi.strike")
	assert_gt(body.end.x - feet.x, 120.0, "the head reaches far forward")
	assert_gt(feet.y - body.position.y, 150.0, "and high up")


func test_title_layers_cover_a_wide_phone_and_stack() -> void:
	for i in 4:
		var tex := Assets.texture(StringName("title.layer.%d" % i))
		assert_gte(tex.get_size().x, 2400.0, "title.layer.%d covers a 20:9 screen" % i)
		assert_eq(tex.get_size().y, 1080.0, "title.layer.%d is a screen tall" % i)
	var sky := Assets.texture(&"title.layer.0").get_image()
	for p: Vector2i in [Vector2i(0, 0), Vector2i(2399, 0), Vector2i(0, 1079), Vector2i(2399, 1079)]:
		assert_eq(sky.get_pixelv(p).a, 1.0, "the sky is opaque at %s" % p)
	for i in range(1, 4):
		var img := Assets.texture(StringName("title.layer.%d" % i)).get_image()
		assert_eq(img.get_pixel(1200, 24).a, 0.0, "title.layer.%d lets the sky show at the top" % i)


func test_charms_are_drawn_large_and_stand_on_their_base() -> void:
	for c: String in CHARMS:
		var id := StringName("charm." + c)
		var size := Assets.texture(id).get_size()
		assert_gte(minf(size.x, size.y), 256.0, "%s is drawn at least 256 px" % id)
		var a := Assets.anchor(id)
		assert_true(Rect2(Vector2.ZERO, size).has_point(a) and a.y > size.y * 0.85, "%s stands on its base" % id)


func test_shelf_boards_lie_inside_the_shelf() -> void:
	var boards := Assets.shelves(&"shrine.shelf")
	var size := Assets.texture(&"shrine.shelf").get_size()
	assert_gte(boards.size(), 2, "the shelf has boards to put charms on")
	for b: Rect2 in boards:
		assert_true(Rect2(Vector2.ZERO, size).encloses(b), "board %s is inside the shelf" % b)
		assert_gt(b.size.x, 256.0 * 3, "a board holds at least three charms side by side")


func test_lights_sit_inside_their_props() -> void:
	var seen := 0
	for id in Assets.ids():
		var lights := Assets.lights(StringName(id))
		if lights.is_empty():
			continue
		seen += 1
		var size := Assets.texture(StringName(id)).get_size()
		for p: Vector2 in lights:
			assert_true(Rect2(Vector2.ZERO, size).has_point(p), "%s: light %s is inside" % [id, p])
	assert_gte(seen, 6, "the lanterns of the night maps name their lights")


## The bounding box of the pixels at least SOLID opaque.
func _body_rect(img: Image) -> Rect2:
	var lo := Vector2i(img.get_width(), img.get_height())
	var hi := Vector2i(-1, -1)
	for y in img.get_height():
		for x in img.get_width():
			if img.get_pixel(x, y).a >= SOLID:
				lo = Vector2i(mini(lo.x, x), mini(lo.y, y))
				hi = Vector2i(maxi(hi.x, x), maxi(hi.y, y))
	return Rect2(Vector2(lo), Vector2(hi - lo + Vector2i.ONE))
