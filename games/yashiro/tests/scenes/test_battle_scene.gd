extends GutTest
## The battle scene turns the run's new events and limits into what the player sees: a pad in a
## wave says "between waves", a missed break shows the yokai healing, a threat marks the tower and
## names it, a broken shield's spirit flies into the counter, a nopperabō wears the New word label
## (explained once per save), a long press opens an info card, and Start wave starts the wave.

const F := preload("res://tests/sim/fixture.gd")

var battle: Battle
var _save_path: String
var _save_data: Dictionary


func before_all() -> void:
	GameSettings.load_translations()
	TranslationServer.set_locale("en")


func before_each() -> void:
	_save_path = SaveGame.local_path
	_save_data = SaveGame.data.duplicate(true)
	SaveGame.local_path = "user://test_battle_scene_save.json"
	SaveGame.data = {}
	battle = Battle.new()
	battle.setup("bamboo_grove", F.words(), Loadout.full(), 5)
	add_child_autofree(battle)


func after_each() -> void:
	SaveGame.data = _save_data
	SaveGame.local_path = _save_path
	DirAccess.remove_absolute("user://test_battle_scene_save.json")


func _start_wave() -> void:
	battle.hud.start_button().pressed.emit()
	battle.run.step()
	F.empty_wave(battle.run)
	F.hold_wave(battle.run)


func _first_pad() -> String:
	return battle.run.pads().keys()[0]


func test_start_wave_starts_the_wave() -> void:
	assert_eq(battle.run.phase, &"prepare")
	battle.hud.start_button().pressed.emit()
	battle.run.step()
	assert_eq(battle.run.phase, &"wave")


func test_a_pad_in_a_wave_says_between_waves() -> void:
	_start_wave()
	var pad_id: String = _first_pad()
	battle.tap(battle.pad_view(pad_id).position)
	assert_false(battle.menu.is_open(), "no build menu in a wave")
	assert_eq(battle.pad_view(pad_id).lock_note(), "Between waves")


func test_a_missed_break_shows_the_yokai_healing() -> void:
	_start_wave()
	var y: Yokai = F.place(battle.run, "word:yama", &"kappa", 2, 100.0)
	battle._on_event({"type": "spawn", "uid": y.uid})
	battle._on_event({"type": "healed_full", "uid": y.uid})
	assert_true(battle.yokai_view(y.uid).is_healing())


func test_a_threat_marks_the_tower_and_names_it() -> void:
	var t: Tower = F.tower(battle.run, _first_pad(), "miko")
	battle._on_event({"type": "tower_threat", "tower_uid": t.uid, "by_uid": 0, "seconds": 2.0})
	assert_true(battle.pad_view(t.pad_id).is_threatened())
	assert_string_contains(battle.hud.toast_text(), "Miko")


func test_a_volley_into_a_resisting_yokai_puffs_once() -> void:
	_start_wave()
	var y: Yokai = F.place(battle.run, "word:yama", &"hitodama", 0, 100.0)
	battle._on_event({"type": "spawn", "uid": y.uid})
	for i: int in 3:
		battle._on_event({"type": "hit", "uid": y.uid, "damage": 1.0, "shielded": false, "resisted": 0.75, "damage_type": &"physical"})
	assert_eq(battle.effects.puffs_shown(), 1)


func test_a_pads_between_waves_note_goes_when_another_action_starts() -> void:
	_start_wave()
	var pad_id: String = _first_pad()
	battle.tap(battle.pad_view(pad_id).position)
	assert_eq(battle.pad_view(pad_id).lock_note(), "Between waves")
	var y: Yokai = F.place(battle.run, "word:yama", &"kappa", 2, 100.0)
	battle._on_event({"type": "spawn", "uid": y.uid})
	battle.ask(&"break", {"yokai_uid": y.uid}, "Break")
	assert_eq(battle.pad_view(pad_id).lock_note(), "", "the question panel is not shown under an old note")


func test_a_shot_through_a_ghost_says_it_passed_through_not_resisted() -> void:
	_start_wave()
	var y: Yokai = F.place(battle.run, "word:yama", &"yurei", 0, 100.0)
	battle._on_event({"type": "spawn", "uid": y.uid})
	battle._on_event({"type": "hit", "uid": y.uid, "damage": 0.0, "shielded": false, "resisted": 1.0, "phased": true, "damage_type": &"spirit"})
	assert_eq(battle.effects.puff_texts(), PackedStringArray([tr("battle.phased")]))


func test_a_half_resisted_hit_on_a_kappa_puffs() -> void:
	_start_wave()
	var y: Yokai = F.place(battle.run, "word:yama", &"kappa", 0, 100.0)
	battle._on_event({"type": "spawn", "uid": y.uid})
	battle._on_event({"type": "hit", "uid": y.uid, "damage": 5.0, "shielded": false, "resisted": 0.5, "damage_type": &"spirit", "resisted_by": &"spirit"})
	assert_eq(battle.effects.puffs_shown(), 1)


func test_a_blow_called_off_clears_the_warning() -> void:
	var t: Tower = F.tower(battle.run, _first_pad(), "miko")
	battle._on_event({"type": "tower_threat", "tower_uid": t.uid, "by_uid": 0, "seconds": 2.0})
	battle._on_event({"type": "threat_cancelled", "tower_uid": t.uid, "by_uid": 0})
	assert_false(battle.pad_view(t.pad_id).is_threatened())


func test_a_broken_shield_pays_spirit_that_flies_home() -> void:
	_start_wave()
	var y: Yokai = F.place(battle.run, "word:yama", &"kappa", 2, 100.0)
	battle._on_event({"type": "spawn", "uid": y.uid})
	battle._on_event({"type": "shield_broken", "uid": y.uid, "layers_left": 1})
	battle._on_event({"type": "spirit", "value": 200, "delta": 20})
	assert_eq(battle.coins_flying(), 1)
	for i: int in 60:
		battle._advance_coins(1.0 / 30.0)
	assert_eq(battle.coins_flying(), 0)
	assert_true(battle.hud.is_spirit_pulsing(), "the counter pulses when it lands")


func test_a_nopperabo_is_labelled_and_explained_once_per_save() -> void:
	_start_wave()
	var y: Yokai = F.place(battle.run, "word:akai", &"nopperabo", 1, 100.0)
	battle._on_event({"type": "spawn", "uid": y.uid})
	assert_eq(battle.yokai_view(y.uid).new_label(), "New word")
	assert_string_contains(battle.hud.note_text(), "counts half")
	var at: Vector2 = battle.to_screen(battle.yokai_view(y.uid).centre())
	assert_false(battle.hud.note_box().grow(60.0).has_point(at), "the note does not cover the yokai it explains")
	battle.hud.note("")
	var again: Yokai = F.place(battle.run, "word:akai", &"nopperabo", 1, 120.0)
	battle._on_event({"type": "spawn", "uid": again.uid})
	assert_eq(battle.hud.note_text(), "", "only the first time in a save")


func test_a_long_press_on_a_yokai_opens_its_info_card() -> void:
	_start_wave()
	var y: Yokai = F.place(battle.run, "word:yama", &"kappa", 2, 100.0)
	battle._on_event({"type": "spawn", "uid": y.uid})
	battle._draw_state(0.0)
	battle.long_press(battle.yokai_view(y.uid).centre())
	var card: InfoCard = null
	for c: Node in battle.info_layer().get_children():
		if c is InfoCard:
			card = c
	assert_not_null(card)
	if card != null:
		assert_eq(card.kind, &"yokai")
		assert_eq(card.id, "kappa")


func test_tapping_a_yokai_without_focus_says_when_it_comes_back() -> void:
	_start_wave()
	var y: Yokai = F.place(battle.run, "word:yama", &"kappa", 3, 100.0)
	battle._on_event({"type": "spawn", "uid": y.uid})
	battle._draw_state(0.0)
	while battle.run.focus >= 1.0:
		battle.run.spend_focus()
	battle.tap(battle.yokai_view(y.uid).centre())
	assert_false(battle.panel.is_busy(), "no question asked")
	assert_string_contains(battle.hud.toast_text(), "next charge")


func test_a_blizzard_draws_every_towers_cut_range() -> void:
	var t: Tower = F.tower(battle.run, _first_pad(), "archer")
	battle._draw_state(0.0)
	assert_false(battle.pad_view(t.pad_id).range_shown())
	battle._on_event({"type": "blizzard", "seconds": 5.0, "range_cut": 0.2})
	battle._draw_state(0.0)
	assert_true(battle.pad_view(t.pad_id).range_shown())
