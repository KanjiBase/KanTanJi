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


func _shows(v: YokaiView, texture: Texture2D) -> bool:
	for c: Node in v.get_children():
		if c is Sprite2D and (c as Sprite2D).visible and (c as Sprite2D).texture == texture:
			return true
	return false
