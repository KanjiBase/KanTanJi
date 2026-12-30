extends GutTest
## A pad redraws when what it shows changes, and only then.


class CountingPad extends PadView:
	var draws: int = 0
	var art_built: int = 0

	func _draw() -> void:
		draws += 1
		super()

	func _art_for(t: Tower) -> StringName:
		art_built += 1
		return super(t)


func _tower(charge: float) -> Tower:
	var t := Tower.new()
	t.uid = 3
	t.tower_id = "archer"
	t.max_hp = 100.0
	t.hp = 100.0
	t.charge = charge
	return t


func test_the_ability_button_appears_when_the_last_bit_of_charge_arrives() -> void:
	var pad := CountingPad.new()
	add_child_autofree(pad)
	var t: Tower = _tower(0.998)
	pad.sync(t, 0.0)
	await wait_process_frames(2)
	var before: int = pad.draws
	t.charge = 1.0
	pad.sync(t, 0.0)
	await wait_process_frames(2)
	assert_true(pad.is_charged())
	assert_gt(pad.draws, before, "the gold button is drawn, not only its glyph")


func test_an_unchanged_tower_does_not_redraw() -> void:
	var pad := CountingPad.new()
	add_child_autofree(pad)
	var t: Tower = _tower(0.5)
	pad.sync(t, 0.0)
	await wait_process_frames(2)
	var before: int = pad.draws
	pad.sync(t, 0.0)
	await wait_process_frames(2)
	assert_eq(pad.draws, before)


func test_the_art_id_is_built_only_when_the_tower_changes() -> void:
	var pad := CountingPad.new()
	add_child_autofree(pad)
	var t: Tower = _tower(0.0)
	for i: int in 5:
		pad.sync(t, 0.0)
	assert_eq(pad.art_built, 1, "not every frame")
	t.tier = 2
	pad.sync(t, 0.0)
	pad.sync(t, 0.0)
	assert_eq(pad.art_built, 2, "once for the upgrade")
	t.ruined = true
	pad.sync(t, 0.0)
	assert_eq(pad.art_built, 2, "ruins are one texture")
	pad.sync(null, 0.0)
	pad.sync(null, 0.0)
	assert_eq(pad.art_built, 2)
