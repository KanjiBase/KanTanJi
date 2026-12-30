class_name Spawner extends RefCounted
## Which yokai a word becomes and how a wave is put together (DESIGN.md "Yokai").

## Lower is weaker: the word most in need of practice comes first.
const WEAKNESS: Dictionary = {"often_missed": 0, "faded": 1, "learning": 2, "new": 3, "known": 4}
const BY_WORD_KIND: Dictionary = {"noun": &"kappa", "verb": &"tengu", "adjective": &"kitsune"}


## The yokai kind of a word by its own data. A word missed in this run no longer counts as known.
static func kind_for(info: ItemInfo, missed: bool = false) -> StringName:
	var standing: String = info.standing
	if missed and standing == "known":
		standing = "learning"
	match standing:
		"known":
			return &"hitodama"
		"new":
			return &"nopperabo"
		"often_missed":
			return &"oni"
	return word_kind(info)


static func word_kind(info: ItemInfo) -> StringName:
	return BY_WORD_KIND.get(info.kind, &"kappa")


## Shield layers the word's own yokai carries, before a wave's promotions.
static func expected_layers(info: ItemInfo, missed: bool, rules: Rules) -> int:
	return int(rules.kind(kind_for(info, missed)).get("shield_layers", 0))


static func weakness(info: ItemInfo) -> int:
	return int(WEAKNESS.get(info.standing, 2))


## Ordinary word yokai a wave's elite and special slots may turn into something else.
const CONVERTIBLE: Array[StringName] = [&"kappa", &"tengu", &"kitsune"]


## The wave table a map plays: its own `wave_table` when it has one, else waves.json.
static func waves_for(map: Dictionary, rules: Rules) -> Array:
	var table: Variant = map.get("wave_table")
	if table is Array and not (table as Array).is_empty():
		return table
	return rules.waves


static func wave_spec(map: Dictionary, rules: Rules, number: int) -> Dictionary:
	var table: Array = waves_for(map, rules)
	if number < 1 or number > table.size():
		return {}
	return table[number - 1]


## The words each wave will carry, decided at the start so build and upgrade can scout ahead.
static func plan(items: Array[ItemInfo], rules: Rules, rng: RandomNumberGenerator, map: Dictionary = {}) -> Array[PackedStringArray]:
	var plans: Array[PackedStringArray] = []
	var deck: Array[ItemInfo] = []
	var first_pass: bool = true
	var table: Array = waves_for(map, rules)
	for w: int in range(1, table.size() + 1):
		var want: int = int((table[w - 1] as Dictionary)["words"])
		var words := PackedStringArray()
		var guard: int = 0
		while words.size() < mini(want, items.size()) and guard < 1000:
			guard += 1
			if deck.is_empty():
				deck = _shuffled(items, rng, first_pass)
				first_pass = false
			var next: ItemInfo = deck.pop_front()
			if not words.has(next.item):
				words.append(next.item)
		plans.append(words)
	return plans


## The deck's first pass keeps often-missed words out of the tutorial waves.
static func _shuffled(items: Array[ItemInfo], rng: RandomNumberGenerator, first_pass: bool) -> Array[ItemInfo]:
	var deck: Array[ItemInfo] = items.duplicate()
	for i: int in range(deck.size() - 1, 0, -1):
		var j: int = rng.randi_range(0, i)
		var tmp: ItemInfo = deck[i]
		deck[i] = deck[j]
		deck[j] = tmp
	if first_pass:
		var calm: Array[ItemInfo] = []
		var hard: Array[ItemInfo] = []
		for info: ItemInfo in deck:
			if info.standing == "often_missed":
				hard.append(info)
			else:
				calm.append(info)
		deck = calm + hard
	return deck


## The spawn list of one wave: entries sorted by time. Missed words lead with extra layers.
static func compose(wave_number: int, planned: PackedStringArray, missed: PackedStringArray,
		items: Dictionary, rules: Rules, map: Dictionary, rng: RandomNumberGenerator) -> Array[Dictionary]:
	var spec: Dictionary = wave_spec(map, rules, wave_number)
	var words: Array[Dictionary] = []
	for item: String in missed:
		if items.has(item):
			words.append({"item": item, "missed": true})
	for item: String in planned:
		if not missed.has(item):
			words.append({"item": item, "missed": false})

	var max_bosses: int = int(spec.get("max_bosses", 1))
	var final_wave: bool = wave_number == waves_for(map, rules).size()
	var boss_kind: StringName = StringName(str(map.get("final_boss", "oni"))) if final_wave else StringName(str(spec.get("boss_kind", "oni")))
	var boss_layers: int = int(map.get("final_boss_layers", 0)) if final_wave else 0
	var bosses: int = 0
	var kinds: Array[StringName] = []
	for w: Dictionary in words:
		var info: ItemInfo = items[w["item"]]
		var k: StringName = kind_for(info, bool(w["missed"]))
		if k == &"oni":
			if bosses < max_bosses:
				k = boss_kind
				bosses += 1
			else:
				k = word_kind(info)
		kinds.append(k)
	if bool(spec.get("boss", false)) and bosses == 0 and not words.is_empty():
		var weakest: int = _weakest_index(words, items)
		kinds[weakest] = boss_kind

	var elites: int = int(spec.get("elites", 0))
	for i: int in range(kinds.size() - 1, -1, -1):
		if elites <= 0:
			break
		if kinds[i] in CONVERTIBLE or kinds[i] == &"nopperabo":
			kinds[i] = &"kamaitachi"
			elites -= 1
	# Special slots take ordinary words from the front, so they do not compete with the elites at
	# the back. A new word keeps its nopperabō: its yokai is the one that teaches it.
	var specials: Dictionary = spec.get("specials", {})
	var front: int = 0
	for special: String in specials:
		for n: int in int(specials[special]):
			while front < kinds.size() and not kinds[front] in CONVERTIBLE:
				front += 1
			if front >= kinds.size():
				break
			kinds[front] = StringName(special)
			front += 1

	var paths: Array = spawn_paths(map)
	var flying: int = int(map.get("flying_path", -1))
	var spacing: float = float(spec["spacing"])
	var hp_scale: float = float(spec["hp_scale"])
	var mods: Dictionary = spec.get("modifiers", {})
	var extra_layers: int = int(rules.num("missed_extra_layers"))
	var entries: Array[Dictionary] = []
	var t: float = 0.0
	var lane: int = 0
	for i: int in words.size():
		var info: ItemInfo = items[words[i]["item"]]
		var k: StringName = kinds[i]
		var kspec: Dictionary = rules.kind(k)
		var missed_word: bool = bool(words[i]["missed"])
		var body_count: int = 1
		if k == &"hitodama":
			var swarm: Array = kspec["swarm"]
			body_count = rng.randi_range(int(swarm[0]), int(swarm[1]))
		var modifiers := PackedStringArray()
		if not (k in Yokai.BOSSES):
			for m: String in mods:
				if rng.randf() < float(mods[m]):
					modifiers.append(m)
		var path_index: int = int(paths[lane % paths.size()])
		lane += 1
		if k == &"tengu" and flying >= 0:
			path_index = flying
		var speed: float = float(kspec["speed"])
		if modifiers.has("swift"):
			speed *= float(rules.num("swift_speed"))
		var hp: float = (float(kspec["hp_base"]) + float(kspec["hp_per_level"]) * info.level) * hp_scale
		var base_layers: int = boss_layers if boss_layers > 0 and k == boss_kind else int(kspec["shield_layers"])
		var layers: int = base_layers + (extra_layers if missed_word else 0)
		for b: int in body_count:
			entries.append({
				"time": t + b * float(kspec.get("swarm_gap", 0.0)),
				"kind": k, "item": info.item, "layers": layers, "hp": hp, "speed": speed,
				"gold": info.standing == "faded", "modifiers": modifiers, "path_index": path_index,
				"leads": missed_word, "lives": int(kspec["lives"]), "kill_spirit": int(kspec["kill_spirit"]),
			})
		t += spacing
	entries.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["time"]) < float(b["time"]))
	return entries


static func spawn_paths(map: Dictionary) -> Array:
	if map.has("spawn_paths"):
		return map["spawn_paths"]
	return [0]


static func _weakest_index(words: Array[Dictionary], items: Dictionary) -> int:
	var best: int = 0
	for i: int in words.size():
		var a: ItemInfo = items[words[i]["item"]]
		var b: ItemInfo = items[words[best]["item"]]
		if bool(words[i]["missed"]) and not bool(words[best]["missed"]):
			best = i
		elif bool(words[i]["missed"]) == bool(words[best]["missed"]) and weakness(a) < weakness(b):
			best = i
	return best
