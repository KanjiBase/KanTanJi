class_name ShrineState extends RefCounted
## What the player set up at the shrine for the next run, kept in the save (SaveGame.data.shrine)
## so it follows the account: the charms to take along, the ema wish, a saisen already paid for,
## and the omikuji drawn today (DESIGN.md "The shrine: charms and offerings").
##
## {charms: [charm id, …], wish: "", saisen: false,
##  omikuji: {day: "YYYY-MM-DD", fortune: "", tied: false, spent: false}}

const KEY: String = "shrine"

var charms: PackedStringArray = PackedStringArray()
var wish: String = ""
var saisen: bool = false
var omikuji_day: String = ""
var fortune: String = ""
var tied: bool = false
var fortune_spent: bool = false


static func from_save(save: Dictionary) -> ShrineState:
	var s := ShrineState.new()
	var raw: Variant = save.get(KEY, {})
	if not raw is Dictionary:
		return s
	var d: Dictionary = raw
	for c: Variant in d.get("charms", []):
		s.charms.append(str(c))
	s.wish = str(d.get("wish", ""))
	s.saisen = bool(d.get("saisen", false))
	var o: Variant = d.get("omikuji", {})
	if o is Dictionary:
		s.omikuji_day = str(o.get("day", ""))
		s.fortune = str(o.get("fortune", ""))
		s.tied = bool(o.get("tied", false))
		s.fortune_spent = bool(o.get("spent", false))
	return s


func to_dict() -> Dictionary:
	return {"charms": Array(charms), "wish": wish, "saisen": saisen,
		"omikuji": {"day": omikuji_day, "fortune": fortune, "tied": tied, "spent": fortune_spent}}


## The shrine's state from the save in use.
static func current() -> ShrineState:
	return from_save(SaveGame.data)


## Writes this state into the save at once; the next SaveGame.store() sends it.
func store() -> void:
	SaveGame.set_value(KEY, to_dict())


# --- omikuji --------------------------------------------------------------------------------

static func today() -> String:
	return Time.get_date_string_from_system()


func can_draw(day: String) -> bool:
	return omikuji_day != day


## Draws today's fortune (free once a day), uniformly over content/rituals.json "omikuji".
func draw(day: String, rng: RandomNumberGenerator, rules: Rules = null) -> String:
	if not can_draw(day):
		return ""
	var r: Rules = rules if rules != null else Rules.current
	var ids: Array = (r.rituals["omikuji"] as Dictionary).keys()
	omikuji_day = day
	fortune = str(ids[rng.randi_range(0, ids.size() - 1)])
	tied = false
	fortune_spent = false
	return fortune


## A bad fortune (凶) speeds the yokai up instead of giving spirit.
static func is_bad(fortune_id: String, rules: Rules = null) -> bool:
	var r: Rules = rules if rules != null else Rules.current
	var spec: Dictionary = (r.rituals["omikuji"] as Dictionary).get(fortune_id, {})
	return spec.has("yokai_speed")


## Ties a bad fortune to the rack, as at a real shrine: it has no effect. "" or a reason.
func tie(rules: Rules = null) -> String:
	if fortune == "" or not is_bad(fortune, rules):
		return "not_bad"
	tied = true
	return ""


## The fortune the next run gets: today's, untied and not used by a run yet.
func active_fortune(day: String) -> String:
	if omikuji_day != day or tied or fortune_spent:
		return ""
	return fortune


# --- loadout --------------------------------------------------------------------------------

## Adds one copy of a charm to the next run's list (as many copies as owned, within the slots).
func take_charm(charm_id: String, owned: Dictionary, slots: int) -> String:
	if int(owned.get(charm_id, 0)) <= 0:
		return "not_owned"
	if charms.count(charm_id) >= int(owned.get(charm_id, 0)):
		return "not_owned"
	if charms.size() >= slots:
		return "no_slot"
	charms.append(charm_id)
	return ""


func put_back(index: int) -> void:
	if index >= 0 and index < charms.size():
		charms.remove_at(index)


## The run's loadout: the shop's unlocks plus the charms (as far as they are owned and fit), the
## saisen, today's fortune and the wish. Charms that no longer fit are dropped from the list.
func loadout_for(owned: Dictionary, day: String, rules: Rules = null) -> Loadout:
	var r: Rules = rules if rules != null else Rules.current
	var l := Loadout.from_owned(owned, r)
	var kept := PackedStringArray()
	for charm_id: String in charms:
		if l.choose_charm(charm_id, owned, r) == "":
			kept.append(charm_id)
	charms = kept
	l.saisen = saisen
	l.fortune = active_fortune(day)
	l.wish = wish if (r.rituals["ema"] as Dictionary).has(wish) else ""
	return l


## A run began with `l`: the saisen and the fortune are used up. The charm list stays for the
## next run; what is still owned then decides how many go along.
func run_started(l: Loadout) -> void:
	if l.saisen:
		saisen = false
	if l.fortune != "":
		fortune_spent = true
