extends RefCounted
## Small, controlled battles for rule tests: one straight path, pads at known spots, hand-placed yokai.

const PATH_Y: float = 500.0


static func straight_map(waves: int = 8) -> Dictionary:
	return {
		"id": "test_line", "paths": [[[0, PATH_Y], [3000, PATH_Y]]], "spawn_paths": [0],
		"pads": [
			{"id": "p1", "x": 1000, "y": 400}, {"id": "p2", "x": 1200, "y": 400},
			{"id": "p3", "x": 1400, "y": 400}, {"id": "p4", "x": 1600, "y": 400},
			{"id": "far", "x": 2900, "y": 100},
		],
		"shrine": [3000, PATH_Y], "waves": waves, "night": false, "unlock_after": null,
	}


static func words() -> Array[ItemInfo]:
	return [
		ItemInfo.make("word:densha", "faded", "noun", 2, PackedStringArray(["den", "sha"])),
		ItemInfo.make("word:denwa", "learning", "noun", 2, PackedStringArray(["den", "wa"])),
		ItemInfo.make("word:yama", "learning", "noun", 1, PackedStringArray(["yama"])),
		ItemInfo.make("word:taberu", "known", "verb", 1, PackedStringArray(["shoku"])),
		ItemInfo.make("word:akai", "new", "adjective", 1, PackedStringArray(["aka"])),
		ItemInfo.make("word:hashiru", "often_missed", "verb", 3, PackedStringArray(["sou"])),
	]


static func run(loadout: Loadout = null, map: Dictionary = {}, rules: Rules = null) -> Run:
	var l: Loadout = loadout if loadout != null else Loadout.from_owned({})
	var m: Dictionary = map if not map.is_empty() else straight_map()
	return Run.create(m, words(), l, 7, rules)


## Into wave 1 with nothing spawned, so a test places exactly the yokai it needs.
static func empty_wave(r: Run) -> void:
	r.start_wave()
	r._queue.clear()
	r.yokai.clear()


## A yokai that stands still at the start of the path, so the wave does not end under a test.
static func hold_wave(r: Run) -> Yokai:
	var guard: Yokai = place(r, "", &"kappa", 0, 0.0, 1000000.0)
	guard.speed = 0.0
	return guard


static func place(r: Run, item: String, kind: StringName, layers: int, distance: float, hp: float = 1000.0) -> Yokai:
	var spec: Dictionary = Rules.current.kind(kind)
	return r._spawn({
		"item": item, "kind": kind, "path_index": 0, "hp": hp, "layers": layers, "gold": false,
		"modifiers": PackedStringArray(), "speed": float(spec["speed"]), "lives": int(spec["lives"]),
		"kill_spirit": int(spec["kill_spirit"]), "leads": false, "distance": distance,
	})


static func steps(r: Run, seconds: float) -> Array[Dictionary]:
	var all: Array[Dictionary] = []
	for n: int in int(roundf(seconds / Run.STEP)):
		all.append_array(r.step())
	return all


static func of_type(events: Array[Dictionary], type: String) -> Array[Dictionary]:
	var out: Array[Dictionary] = []
	for e: Dictionary in events:
		if str(e["type"]) == type:
			out.append(e)
	return out


## A tower placed without paying, also mid-wave, for rule tests that are not about the economy
## or the Prepare rule.
static func tower(r: Run, pad_id: String, tower_id: String, tier: int = 1, branch: String = "") -> Tower:
	var spirit: int = r.spirit
	var phase: StringName = r.phase
	r.spirit = 100000
	r.phase = &"prepare"
	var reason: String = r.build(pad_id, tower_id)
	if reason != "":
		push_error("fixture build failed: " + reason)
		return null
	var t: Tower = r.tower_on(pad_id)
	while t.tier < tier:
		reason = r.upgrade(t.uid, branch if t.tier == 2 else "")
		if reason != "":
			push_error("fixture upgrade failed: " + reason)
			return null
	r.spirit = spirit
	r.phase = phase
	return t

