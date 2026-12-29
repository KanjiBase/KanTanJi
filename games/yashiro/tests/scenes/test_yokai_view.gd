extends GutTest
## A yokai shows one shield ring per layer, each smaller than the one outside it; breaking a
## layer takes the outermost ring away; a hit shows the hurt frame for a moment.


func _yokai(layers: int, kind: StringName = &"oni") -> Yokai:
	var y := Yokai.new()
	y.uid = 7
	y.kind = kind
	y.shield_layers = layers
	y.hp = 100.0
	y.max_hp = 100.0
	return y


func _view(y: Yokai) -> YokaiView:
	var v := YokaiView.new()
	add_child_autofree(v)
	v.setup(y)
	return v


func _visible_scales(v: YokaiView) -> Array[float]:
	var out: Array[float] = []
	for c: Node in v.get_children():
		if c is Sprite2D and (c as Sprite2D).visible and (c as Sprite2D).texture in [Assets.texture(&"yokai.shield"), Assets.texture(&"yokai.shield.cracked")]:
			out.append(snappedf((c as Sprite2D).scale.x, 0.001))
	return out


func test_each_layer_is_a_ring_smaller_than_the_one_outside_it() -> void:
	var v: YokaiView = _view(_yokai(3))
	assert_eq(v.rings_shown(), 3)
	var scales: Array[float] = _visible_scales(v)
	assert_eq(scales.size(), 3)
	assert_gt(scales[0], scales[1])
	assert_gt(scales[1], scales[2])
	assert_almost_eq(scales[1] / scales[0], 1.0 - YokaiView.RING_STEP, 0.01)


func test_breaking_a_layer_takes_the_outermost_ring_away() -> void:
	var y: Yokai = _yokai(2)
	var v: YokaiView = _view(y)
	var before: Array[float] = _visible_scales(v)
	y.shield_layers = 1
	v.sync(y)
	assert_eq(_visible_scales(v), [before[1]] as Array[float], "the inner ring stays as it was")
	y.shield_layers = 0
	v.sync(y)
	assert_eq(v.rings_shown(), 0)


func test_only_the_outermost_ring_shows_the_crack() -> void:
	var y: Yokai = _yokai(2)
	y.cracked = 0.5
	var v: YokaiView = _view(y)
	var cracked: int = 0
	for c: Node in v.get_children():
		if c is Sprite2D and (c as Sprite2D).visible and (c as Sprite2D).texture == Assets.texture(&"yokai.shield.cracked"):
			cracked += 1
	assert_eq(cracked, 1)


func test_a_hit_shows_the_hurt_frame_then_walks_on() -> void:
	var v: YokaiView = _view(_yokai(0, &"kappa"))
	v.flash()
	var hurt: Texture2D = Assets.texture(&"yokai.kappa.hurt")
	assert_true(_shows(v, hurt), "hurt frame")
	v.advance(YokaiView.HURT_SECONDS + 0.01)
	assert_false(_shows(v, hurt), "back to the walk")


func test_a_kill_dissolves_the_death_frame_and_frees_the_view() -> void:
	var v: YokaiView = _view(_yokai(0, &"kappa"))
	v.die()
	assert_true(_shows(v, Assets.texture(&"yokai.kappa.death")))
	assert_true(v.advance(YokaiView.DEATH_SECONDS * 0.5), "still dissolving")
	assert_false(v.advance(YokaiView.DEATH_SECONDS), "done: back to the pool")


func _ring_xs(v: YokaiView) -> Array[float]:
	var out: Array[float] = []
	for c: Node in v.get_children():
		if c is Sprite2D and (c as Sprite2D).visible and (c as Sprite2D).texture in [Assets.texture(&"yokai.shield"), Assets.texture(&"yokai.shield.cracked")]:
			out.append(snappedf((c as Sprite2D).position.x, 0.01))
	return out


func test_rings_stay_on_the_shield_after_a_shudder_either_way_round() -> void:
	# The kind whose shield sits furthest off its feet, so a ring snapping back to x = 0 shows.
	var best: StringName = &"oni"
	for k: StringName in [&"oni", &"kappa", &"tengu", &"kitsune", &"yurei", &"nurikabe", &"rokurokubi", &"karakasa", &"kamaitachi", &"nopperabo", &"jorogumo", &"tsuchigumo"]:
		if absf(YokaiView.shield_spec(StringName("yokai.%s.walk" % k), 1.0).x) > absf(YokaiView.shield_spec(StringName("yokai.%s.walk" % best), 1.0).x):
			best = k
	for heading: int in [1, -1]:
		var v: YokaiView = _view(_yokai(2, best))
		v.face(heading)
		var before: Array[float] = _ring_xs(v)
		assert_ne(before[0], 0.0, "%s's shield is off centre" % best)
		v.shudder()
		v.advance(YokaiView.SHUDDER_SECONDS + 0.05)
		assert_eq(_ring_xs(v), before, "heading %d: the rings are back on the shield centre" % heading)


func _shows(v: YokaiView, texture: Texture2D) -> bool:
	for c: Node in v.get_children():
		if c is Sprite2D and (c as Sprite2D).visible and (c as Sprite2D).texture == texture:
			return true
	return false
