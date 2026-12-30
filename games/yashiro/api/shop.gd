extends Node
## Autoload Shop: Yashiro's shop on the server (docs/ext-api.md "The shop").
##
## The server makes buying and using idempotent by an id the game picks. When a buy or use got
## no reply (or a 5xx), the next try for the same item sends the same id again, so a purchase that
## did go through is not paid twice. The waiting ids are kept in user://shop_pending.json, written
## before the request goes out, so this holds even when the game is closed in between.

const APP := "yashiro"
const PENDING_PATH := "user://shop_pending.json"
const PURCHASE := "purchase"
const USE := "use"

var api: Node
var pending_path: String = PENDING_PATH

var _catalogue: Dictionary = {}
## {PURCHASE: {item_id: id}, USE: {item_id: id}}; read from pending_path on first use.
var _pending: Dictionary = {}


func _ready() -> void:
	if api == null:
		api = get_node("/root/Api")


## {items: [{id, name, kind, price, requires, max_stack, owned}], balances}; cached after the
## first good reply until `refresh`.
func catalogue(refresh: bool = false) -> Dictionary:
	if not _catalogue.is_empty() and not refresh:
		return _catalogue
	var reply: Dictionary = await api.request(HTTPClient.METHOD_GET, "/apps/%s/shop" % APP)
	if not reply.has("error"):
		_catalogue = reply
	return reply


func buy(item_id: String) -> Dictionary:
	var purchase_id := _id_for(PURCHASE, item_id)
	var path := "/apps/%s/shop/%s" % [APP, item_id.uri_encode()]
	var reply: Dictionary = await api.request(HTTPClient.METHOD_POST, path, {"purchase_id": purchase_id})
	_settle(PURCHASE, item_id, reply)
	return reply


func use(item_id: String) -> Dictionary:
	var use_id := _id_for(USE, item_id)
	var path := "/apps/%s/items/%s/use" % [APP, item_id.uri_encode()]
	var reply: Dictionary = await api.request(HTTPClient.METHOD_POST, path, {"use_id": use_id})
	_settle(USE, item_id, reply)
	return reply


## How many of the item the player has, from the cached catalogue and later buys and uses.
func owns(item_id: String) -> int:
	var entry := _entry(item_id)
	return int(entry.get("owned", 0))


func _id_for(kind: String, item_id: String) -> String:
	var pending := _pending_of(kind)
	if not pending.has(item_id):
		pending[item_id] = Uuid.v4()
		_write_pending()
	return pending[item_id]


func _settle(kind: String, item_id: String, reply: Dictionary) -> void:
	# No reply or a server error: it may have gone through, so keep the id for the retry.
	var status: int = reply.get("error", -1)
	if status == ApiTransport.NETWORK_ERROR or status >= 500:
		return
	if _pending_of(kind).erase(item_id):
		_write_pending()
	if reply.has("error"):
		return
	var entry := _entry(item_id)
	if not entry.is_empty() and reply.has("owned"):
		entry["owned"] = reply["owned"]
	if reply.has("balances") and not _catalogue.is_empty():
		_catalogue["balances"] = reply["balances"]


func _pending_of(kind: String) -> Dictionary:
	if _pending.is_empty():
		_pending = {PURCHASE: {}, USE: {}}
		_read_pending()
	return _pending[kind]


func _read_pending() -> void:
	if not FileAccess.file_exists(pending_path):
		return
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(pending_path))
	if not parsed is Dictionary:
		return
	for kind: String in [PURCHASE, USE]:
		var kept: Variant = parsed.get(kind, {})
		if kept is Dictionary:
			for item_id: Variant in kept:
				_pending[kind][str(item_id)] = str(kept[item_id])


func _write_pending() -> void:
	var file := FileAccess.open(pending_path, FileAccess.WRITE)
	if file == null:
		push_error("Could not write %s (%s)." % [pending_path, error_string(FileAccess.get_open_error())])
		return
	file.store_string(JSON.stringify(_pending))


func _entry(item_id: String) -> Dictionary:
	for entry: Variant in _catalogue.get("items", []):
		if entry is Dictionary and entry.get("id") == item_id:
			return entry
	return {}
