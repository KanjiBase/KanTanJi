extends GutTest
## Yokai are drawn between sim steps, so motion stays smooth at any frame rate.

func _yokai(uid: int, at: Vector2) -> Yokai:
	var y := Yokai.new()
	y.uid = uid
	y.position = at
	return y


func test_blends_between_the_last_two_steps() -> void:
	var track := PositionTrack.new()
	var y: Yokai = _yokai(1, Vector2(0, 0))
	var list: Array[Yokai] = [y]
	track.record(list)
	y.position = Vector2(10, 4)
	track.record(list)
	assert_eq(track.at(1, 0.0), Vector2(0, 0))
	assert_eq(track.at(1, 0.5), Vector2(5, 2))
	assert_eq(track.at(1, 1.0), Vector2(10, 4))
	assert_eq(track.at(1, 2.0), Vector2(10, 4), "never runs ahead of the sim")


func test_a_new_yokai_starts_where_it_is() -> void:
	var track := PositionTrack.new()
	var list: Array[Yokai] = [_yokai(7, Vector2(300, 200))]
	track.record(list)
	assert_eq(track.at(7, 0.0), Vector2(300, 200), "not sliding in from the corner")


func test_several_steps_in_one_frame_blend_from_the_last() -> void:
	var track := PositionTrack.new()
	var y: Yokai = _yokai(1, Vector2(0, 0))
	var list: Array[Yokai] = [y]
	for x: float in [0.0, 10.0, 20.0, 30.0]:
		y.position = Vector2(x, 0)
		track.record(list)
	assert_eq(track.at(1, 0.0), Vector2(20, 0))


func test_heading_follows_the_last_step() -> void:
	var track := PositionTrack.new()
	var y: Yokai = _yokai(1, Vector2(50, 0))
	var list: Array[Yokai] = [y]
	track.record(list)
	assert_eq(track.heading(1), 0)
	y.position = Vector2(40, 0)
	track.record(list)
	assert_eq(track.heading(1), -1, "pushed back or walking left: the sprite flips")
	y.position = Vector2(45, 0)
	track.record(list)
	assert_eq(track.heading(1), 1)


func test_forgets_yokai_that_left_the_board() -> void:
	var track := PositionTrack.new()
	var a: Yokai = _yokai(1, Vector2.ZERO)
	var b: Yokai = _yokai(2, Vector2.ONE)
	var both: Array[Yokai] = [a, b]
	track.record(both)
	var only_b: Array[Yokai] = [b]
	track.record(only_b)
	assert_false(track.has(1))
	assert_true(track.has(2))
	var c: Yokai = _yokai(3, Vector2(5, 5))
	var swap: Array[Yokai] = [c]
	track.record(swap)
	assert_false(track.has(2), "one leaving as another arrives in the same step")
	assert_true(track.has(3))
