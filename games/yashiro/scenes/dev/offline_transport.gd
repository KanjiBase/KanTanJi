class_name OfflineTransport extends ApiTransport
## A pretend KanTanJi for playing and screenshots without a server (dev only, `-- --offline`).
## It answers the ext API routes the game uses from scenes/dev/sample_words.json: sessions,
## questions, local grading, hints, finish, the shop (scenes/dev/shop_catalogue.json, a copy of the
## server's data/game-catalogs/yashiro.json, since an export cannot read outside res://) with a fake
## balance, saves and connecting. The real Api, Session and Shop code runs on top of it unchanged.

const SAMPLE_PATH: String = "res://scenes/dev/sample_words.json"
const CATALOGUE_PATH: String = "res://scenes/dev/shop_catalogue.json"
## The server's queue rule (docs/ext-api.md): about 60 % due, 30 % known, 10 % new.
const DEAL_SHARES: Dictionary = {"due": 0.6, "known": 0.3, "new": 0.1}
## Distractors are drawn at random from this many times the options needed among the closest
## candidates (same kind, similar length), so the same options do not come back every time.
const DISTRACTOR_POOL: int = 4
const PREFIX: String = "/api/ext/v1"
const BAMBOO_PER_RIGHT: int = 5

## Meanings are given in this language ("en" or "cs").
var language: String = "en"
var balance: int = 0
var daily_cap: int = 150
var paid_today: int = 0

var _words: Array[Dictionary] = []
var _shop: Array = []
var _owned: Dictionary = {}
var _rng := RandomNumberGenerator.new()
var _session: String = ""
var _session_count: int = 0
var _questions: Dictionary = {}
var _answers: Dictionary = {}
var _finished: Dictionary = {}
var _next_question: int = 0
var _save: Dictionary = {"version": 0, "data": {}}
var _purchases: Dictionary = {}


func _init(rng_seed: int = 7, path: String = SAMPLE_PATH, catalogue_path: String = CATALOGUE_PATH) -> void:
	_rng.seed = rng_seed
	var doc: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	assert(doc is Dictionary, "cannot read " + path)
	var families: Dictionary = {}
	for raw: Variant in doc["words"]:
		var w: Dictionary = raw
		var fams := PackedStringArray()
		for ch: String in str(w["surface"]):
			if _is_kanji(ch) and not fams.has(families.get(ch, "")):
				if not families.has(ch):
					families[ch] = "k%d" % (families.size() + 1)
				fams.append(families[ch])
		w["item"] = "word:%d" % (_words.size() + 1)
		w["families"] = fams
		_words.append(w)
	balance = int(doc.get("balance", 500))
	daily_cap = int(doc.get("daily_cap", 150))
	var shop_doc: Variant = JSON.parse_string(FileAccess.get_file_as_string(catalogue_path))
	assert(shop_doc is Dictionary, "cannot read " + catalogue_path)
	_shop = shop_doc["items"]


func send(method: int, url: String, _headers: PackedStringArray, body: String) -> Dictionary:
	var at: int = url.find(PREFIX)
	var path: String = url.substr(at + PREFIX.length()) if at >= 0 else url
	var query: int = path.find("?")
	if query >= 0:
		path = path.left(query)
	var data: Variant = JSON.parse_string(body) if body != "" else {}
	var input: Dictionary = data if data is Dictionary else {}
	var parts: PackedStringArray = path.trim_prefix("/").split("/")
	return route(method, parts, input)


func route(method: int, parts: PackedStringArray, input: Dictionary) -> Dictionary:
	match parts[0]:
		"me":
			return _ok({"display_name": "Offline", "scopes": ["practice", "progress:read", "spend"], "app": "yashiro"})
		"connect":
			if parts.size() == 1:
				return _ok({"device_code": "offline", "user_code": "OFFL-INE7", "expires_in": 600, "interval": 1}, 201)
			return _ok({"status": "approved", "token": "offline", "app": "yashiro", "scopes": ["practice", "progress:read", "spend"]})
		"sessions":
			if parts.size() == 1:
				return _start(input)
			if parts[1] != _session and not _finished.has(parts[1]):
				return _error(404, "No such session.")
			match parts[2] if parts.size() > 2 else "":
				"questions":
					return _question(input)
				"answers":
					return _answer(input)
				"hints":
					return _hint(input)
				"finish":
					return _finish(parts[1])
		"apps":
			if parts.size() >= 3 and parts[2] == "shop":
				if method == HTTPClient.METHOD_GET:
					return _ok(catalogue())
				return _buy(parts[3].uri_decode(), str(input.get("purchase_id", "")))
			if parts.size() >= 5 and parts[2] == "items" and parts[4] == "use":
				return _use(parts[3].uri_decode())
			if parts.size() >= 3 and parts[2] == "save":
				if method == HTTPClient.METHOD_GET:
					return _ok(_save)
				if int(input.get("version", -1)) != int(_save["version"]):
					return _error(409, "The save changed.", _save)
				_save = {"version": int(_save["version"]) + 1, "data": input.get("data", {})}
				return _ok({"version": _save["version"], "updated_at": "offline"})
	return _error(404, "Not served offline.")


## The answer key of an issued question, for the dev bot only (battle_demo.tscn): option id for a
## choice, the kana for a typed one, and the romaji a player would type.
func answer_for(question_id: String) -> Dictionary:
	var q: Dictionary = _questions.get(question_id, {})
	if q.is_empty():
		return {}
	var w: Dictionary = word(str(q["item"]))
	return {"option_id": q["correct"], "text": w["reading"], "romaji": w["romaji"]}


func catalogue() -> Dictionary:
	var items: Array = []
	for raw: Variant in _shop:
		var e: Dictionary = (raw as Dictionary).duplicate(true)
		var names: Dictionary = e["name"]
		e["name"] = names.get(language, names["en"])
		e["owned"] = int(_owned.get(e["id"], 0))
		items.append(e)
	return {"items": items, "balances": _balances()}


func _start(input: Dictionary) -> Dictionary:
	_session_count += 1
	_session = "offline-%d" % _session_count
	_questions.clear()
	_answers.clear()
	var items: Array = []
	for w: Dictionary in deal(int(input.get("size", 10))):
		items.append({"item": w["item"], "standing": w["standing"],
			"traits": {"kind": w["kind"], "level": w["level"], "families": Array(w["families"])}})
	return _ok({"session_id": _session, "expires_at": "offline", "items": items})


func _question(input: Dictionary) -> Dictionary:
	var item: String = str(input.get("item", ""))
	var w: Dictionary = word(item)
	if w.is_empty():
		return _error(422, "The item is not in the session.")
	var skill: String = str(input.get("skill", "meaning"))
	var form: String = str(input.get("form", "choice"))
	if form == "typed" and skill == "meaning":
		return _error(422, "That form is not available.")
	_next_question += 1
	var qid: String = "q%d" % _next_question
	var prompt: Dictionary = {"vocab_id": item, "kanji": "", "surface": w["surface"], "reading": w["reading"], "segments": [], "meaning": null}
	if skill == "reading":
		prompt["reading"] = ""
	elif skill == "recall":
		prompt = {"vocab_id": item, "kanji": "", "surface": "", "reading": "", "segments": [], "meaning": _meaning(w)}
	var options: Array = []
	var correct: String = ""
	if form == "choice":
		var pool: Array[Dictionary] = distractors(w, int(input.get("options", 4)) - 1, skill)
		pool.append(w)
		_shuffle(pool)
		for n: int in pool.size():
			var oid: String = "%s-o%d" % [qid, n]
			options.append({"id": oid, "text": _option_text(pool[n], skill)})
			if pool[n] == w:
				correct = oid
	_questions[qid] = {"item": item, "skill": skill, "form": form, "correct": correct}
	return _ok({"question_id": qid, "item": item, "skill": skill, "form": form, "prompt": prompt,
		"options": options, "typed_input": "kana"})


func _answer(input: Dictionary) -> Dictionary:
	var qid: String = str(input.get("question_id", ""))
	if _answers.has(qid):
		return _ok(_answers[qid])
	var q: Dictionary = _questions.get(qid, {})
	if q.is_empty():
		return _error(404, "No such question.")
	var w: Dictionary = word(str(q["item"]))
	var right: bool
	if str(q["form"]) == "choice":
		right = str(input.get("option_id", "")) == str(q["correct"])
	else:
		right = _same_kana(str(input.get("text", "")), str(w["reading"]))
	var reply: Dictionary = {"question_id": qid, "credit": 1 if right else 0, "counts": 1, "moves_schedule": true,
		"solution": {"surface": w["surface"], "reading": w["reading"], "meaning": _meaning(w),
			"correct_option_id": q["correct"] if str(q["correct"]) != "" else null}}
	_answers[qid] = reply
	return _ok(reply)


func _hint(input: Dictionary) -> Dictionary:
	var w: Dictionary = word(str(input.get("item", "")))
	if w.is_empty() or str(w["standing"]) != "new":
		return _error(422, "Hints are only for new words.")
	return _ok({"item": w["item"], "surface": w["surface"], "reading": w["reading"], "meaning": _meaning(w)})


func _finish(session_id: String) -> Dictionary:
	if _finished.has(session_id):
		return _ok(_finished[session_id])
	var right: int = 0
	for qid: String in _answers:
		if int(_answers[qid]["credit"]) >= 1:
			right += 1
	var earned: int = right * BAMBOO_PER_RIGHT
	var paid: int = mini(earned, maxi(0, daily_cap - paid_today))
	paid_today += paid
	balance += paid
	var reply: Dictionary = {"rewards": [{"currency": "bamboo", "amount": paid}], "balances": _balances(),
		"capped": paid < earned, "progress": []}
	_finished[session_id] = reply
	if session_id == _session:
		_session = ""
	return _ok(reply)


func _buy(item_id: String, purchase_id: String) -> Dictionary:
	if _purchases.has(purchase_id):
		return _ok(_purchases[purchase_id])
	var entry: Dictionary = {}
	for raw: Variant in _shop:
		if str(raw["id"]) == item_id:
			entry = raw
	if entry.is_empty():
		return _error(404, "No such item.")
	for need: Variant in entry["requires"]:
		if int(_owned.get(need, 0)) <= 0:
			return _error(422, "Buy what it needs first.")
	var owned: int = int(_owned.get(item_id, 0))
	var kind: String = str(entry["kind"])
	if kind == "permanent" and owned > 0:
		return _ok({"item": item_id, "owned": 1, "spent": 0, "balances": _balances()})
	if kind == "consumable" and owned >= int(entry["max_stack"]):
		return _error(409, "You cannot carry more.")
	if balance < int(entry["price"]):
		return _error(409, "Not enough bamboo.")
	balance -= int(entry["price"])
	if kind != "instant":
		_owned[item_id] = owned + 1
	var reply: Dictionary = {"item": item_id, "owned": int(_owned.get(item_id, 0)), "spent": int(entry["price"]), "balances": _balances()}
	_purchases[purchase_id] = reply
	return _ok(reply)


func _use(item_id: String) -> Dictionary:
	var owned: int = int(_owned.get(item_id, 0))
	if owned <= 0:
		return _error(409, "You have none.")
	_owned[item_id] = owned - 1
	return _ok({"item": item_id, "owned": owned - 1})


func _balances() -> Array:
	return [{"currency": "bamboo", "amount": balance}]


func word(item: String) -> Dictionary:
	for w: Dictionary in _words:
		if str(w["item"]) == item:
			return w
	return {}


func _meaning(w: Dictionary) -> String:
	return str(w.get(language, w["en"]))


func _option_text(w: Dictionary, skill: String) -> String:
	match skill:
		"meaning":
			return _meaning(w)
		"reading":
			return str(w["reading"])
	return str(w["surface"])


## Up to `count` other words for a choice. Their option texts differ from each other and from the
## word's own (速い and 早い share はやい), the same kind and a similar length are preferred, and
## which of the close ones come is random.
func distractors(w: Dictionary, count: int, skill: String) -> Array[Dictionary]:
	var own: String = _option_text(w, skill)
	var scored: Array = []
	for c: Dictionary in _words:
		var text: String = _option_text(c, skill)
		if c == w or text == own:
			continue
		var score: float = absf(text.length() - own.length()) + _rng.randf() * 2.0
		if str(c["kind"]) != str(w["kind"]):
			score += 10.0
		scored.append([score, c])
	scored.sort_custom(func(a: Array, b: Array) -> bool: return float(a[0]) < float(b[0]))
	var pool: Array = scored.slice(0, count * DISTRACTOR_POOL)
	_shuffle(pool)
	pool.append_array(scored.slice(count * DISTRACTOR_POOL))
	var out: Array[Dictionary] = []
	var seen: Dictionary = {own: true}
	for entry: Array in pool:
		var c: Dictionary = entry[1]
		var text: String = _option_text(c, skill)
		if seen.has(text):
			continue
		seen[text] = true
		out.append(c)
		if out.size() == count:
			break
	return out


## The words of a session of `size`, mixed by the server's queue rule; a group that runs short is
## filled from the others.
func deal(size: int) -> Array[Dictionary]:
	var groups: Dictionary = {"due": [], "known": [], "new": []}
	for w: Dictionary in _words:
		(groups[_group(str(w["standing"]))] as Array).append(w)
	var out: Array[Dictionary] = []
	var rest: Array = []
	for g: String in groups:
		var list: Array = groups[g]
		_shuffle(list)
		var take: int = roundi(size * float(DEAL_SHARES[g]))
		for w: Dictionary in list.slice(0, take):
			out.append(w)
		rest.append_array(list.slice(take))
	_shuffle(rest)
	for w: Dictionary in rest:
		if out.size() >= size:
			break
		out.append(w)
	out.resize(mini(out.size(), size))
	_shuffle(out)
	return out


static func _group(standing: String) -> String:
	if standing == "known" or standing == "new":
		return standing
	return "due"


func _shuffle(list: Array) -> void:
	for i: int in range(list.size() - 1, 0, -1):
		var j: int = _rng.randi_range(0, i)
		var tmp: Variant = list[i]
		list[i] = list[j]
		list[j] = tmp


static func _same_kana(typed: String, reading: String) -> bool:
	return _hiragana(typed.strip_edges()) == _hiragana(reading)


static func _hiragana(text: String) -> String:
	var out: String = ""
	for i: int in text.length():
		var code: int = text.unicode_at(i)
		out += String.chr(code - 0x60) if code >= 0x30A1 and code <= 0x30F6 else text[i]
	return out


static func _is_kanji(ch: String) -> bool:
	var code: int = ch.unicode_at(0)
	return code >= 0x4E00 and code <= 0x9FFF


static func _ok(body: Dictionary, status: int = 200) -> Dictionary:
	return {"status": status, "headers": PackedStringArray(), "body": JSON.stringify(body)}


static func _error(status: int, detail: String, extra: Dictionary = {}) -> Dictionary:
	var body: Dictionary = extra.duplicate()
	body["detail"] = detail
	return {"status": status, "headers": PackedStringArray(), "body": JSON.stringify(body)}
