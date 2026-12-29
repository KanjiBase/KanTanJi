extends Node
## Autoload Shop: Yashiro's shop on the server (docs/ext-api.md "The shop").
##
## The server makes buying and using idempotent by an id the game picks. When a buy or use got
## no reply (or a 5xx), the next try for the same item sends the same id again, so a purchase that did go
## through is not paid twice.

const APP := "yashiro"

var api: Node

var _catalogue: Dictionary = {}
var _pending_purchase: Dictionary[String, String] = {}
var _pending_use: Dictionary[String, String] = {}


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
	var purchase_id := _id_for(_pending_purchase, item_id)
	var path := "/apps/%s/shop/%s" % [APP, item_id.uri_encode()]
	var reply: Dictionary = await api.request(HTTPClient.METHOD_POST, path, {"purchase_id": purchase_id})
	_settle(_pending_purchase, item_id, reply)
	return reply


func use(item_id: String) -> Dictionary:
	var use_id := _id_for(_pending_use, item_id)
	var path := "/apps/%s/items/%s/use" % [APP, item_id.uri_encode()]
	var reply: Dictionary = await api.request(HTTPClient.METHOD_POST, path, {"use_id": use_id})
	_settle(_pending_use, item_id, reply)
	return reply


## How many of the item the player has, from the cached catalogue and later buys and uses.
func owns(item_id: String) -> int:
	var entry := _entry(item_id)
	return int(entry.get("owned", 0))


func _id_for(pending: Dictionary[String, String], item_id: String) -> String:
	if not pending.has(item_id):
		pending[item_id] = Uuid.v4()
	return pending[item_id]


func _settle(pending: Dictionary[String, String], item_id: String, reply: Dictionary) -> void:
	# No reply or a server error: it may have gone through, so keep the id for the retry.
	var status: int = reply.get("error", -1)
	if status == ApiTransport.NETWORK_ERROR or status >= 500:
		return
	pending.erase(item_id)
	if reply.has("error"):
		return
	var entry := _entry(item_id)
	if not entry.is_empty() and reply.has("owned"):
		entry["owned"] = reply["owned"]
	if reply.has("balances") and not _catalogue.is_empty():
		_catalogue["balances"] = reply["balances"]


func _entry(item_id: String) -> Dictionary:
	for entry: Variant in _catalogue.get("items", []):
		if entry is Dictionary and entry.get("id") == item_id:
			return entry
	return {}
