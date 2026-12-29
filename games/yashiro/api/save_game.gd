extends Node
## Autoload SaveGame: the save, kept in user://save.json and synced with the server
## (docs/ext-api.md "Saves").
##
## The server stores any object under a version. When another device saved in between (409),
## the two saves are merged so nothing earned is lost, and the merge is sent once more.
##
## The local file is {version, dirty, owner, data}; `owner` (see owner_of) keeps one account's
## save from being merged into another's. Only `data` goes to the server. Its shape (only the
## game reads it):
##   stars:       {map_id: 0..3}  best result per map
##   opened:      [map_id, …]     maps the player may enter
##   settings:    {…}             e.g. calm, volume
##   settings_at: int             unix seconds of the last settings change, to keep the newer

const APP := "yashiro"
const LOCAL_PATH := "user://save.json"

var api: Node
var local_path: String = LOCAL_PATH
var data: Dictionary = {}
var version: int = 0
## True while the local copy has changes the server has not taken yet.
var dirty: bool = false
## The error of the last sync that failed, {} after one that worked.
var last_error: Dictionary = {}
## owner_of(server, account) of the save in memory; "" for one made before any account.
var save_owner: String = ""

var _claimed_owner: String = ""
var _claimed_token: String = ""


func _ready() -> void:
	if api == null:
		api = get_node("/root/Api")


func load_save() -> void:
	_read_local()
	if api.token == "":
		return
	if not await _claim():
		return
	var remote: Dictionary = await _get_remote()
	if remote.has("error"):
		last_error = remote
		return
	if dirty:
		data = merge(data, remote["data"])
		version = remote["version"]
		await store()
	else:
		data = remote["data"]
		version = remote["version"]
		last_error = {}
		_write_local()


## Writes the local copy, then PUTs it. On 409 merges with the stored save and retries once.
## Before the first PUT for a token, learns whose save this is through load_save().
func store() -> void:
	dirty = true
	_write_local()
	if api.token == "":
		return
	if not _claimed():
		await load_save()
		return
	var reply: Dictionary = await _put()
	if reply.get("error", -1) == 409:
		var remote: Dictionary = await _get_remote()
		if remote.has("error"):
			last_error = remote
			return
		data = merge(data, remote["data"])
		version = remote["version"]
		_write_local()
		reply = await _put()
	if reply.has("error"):
		last_error = reply
		return
	version = int(reply.get("version", version + 1))
	dirty = false
	last_error = {}
	_write_local()


## The changes below are on disk at once, so closing the game cannot lose them; store() sends them.
func record_stars(map_id: String, stars: int) -> void:
	var best: Dictionary = data.get_or_add("stars", {})
	if stars <= int(best.get(map_id, 0)):
		return
	best[map_id] = stars
	_changed()


func open_map(map_id: String) -> void:
	var opened: Array = data.get_or_add("opened", [])
	if opened.has(map_id):
		return
	opened.append(map_id)
	_changed()


func set_setting(key: String, value: Variant) -> void:
	var settings: Dictionary = data.get_or_add("settings", {})
	settings[key] = value
	data["settings_at"] = int(Time.get_unix_time_from_system())
	_changed()


## Any other key of the save (the shrine's next-run state, flags such as help seen). It merges as
## "this device's value wins".
func set_value(key: String, value: Variant) -> void:
	if data.get(key) == value:
		return
	data[key] = value
	_changed()


## Who a save belongs to: the server and the account on it, hashed so the file names neither.
static func owner_of(server: String, display_name: String) -> String:
	return ("%s\n%s" % [server, display_name]).sha256_text()


## Nothing earned is lost: the best stars per map, every map opened on either side, the newer
## settings. Other keys: this device's value wins.
static func merge(mine: Dictionary, theirs: Dictionary) -> Dictionary:
	var merged := theirs.duplicate(true)
	merged.merge(mine.duplicate(true), true)

	var stars: Dictionary = {}
	for side: Dictionary in [theirs.get("stars", {}), mine.get("stars", {})]:
		for map_id: Variant in side:
			stars[map_id] = maxi(int(stars.get(map_id, 0)), int(side[map_id]))
	merged["stars"] = stars

	var opened: Array = []
	for side: Array in [theirs.get("opened", []), mine.get("opened", [])]:
		for map_id: Variant in side:
			if not opened.has(map_id):
				opened.append(map_id)
	opened.sort()
	merged["opened"] = opened

	var newer := theirs if int(theirs.get("settings_at", 0)) > int(mine.get("settings_at", 0)) else mine
	merged["settings"] = newer.get("settings", {}).duplicate(true)
	merged["settings_at"] = int(newer.get("settings_at", 0))
	return merged


func _changed() -> void:
	dirty = true
	_write_local()


func _claimed() -> bool:
	return save_owner != "" and save_owner == _claimed_owner and api.token == _claimed_token


## Asks the server whose token this is. A local save of another account or server is dropped
## for this one's, never merged; one made before any account is taken by the first. False
## when the server could not say, and then nothing is synced.
func _claim() -> bool:
	if _claimed():
		return true
	var me: Dictionary = await api.request(HTTPClient.METHOD_GET, "/me")
	if me.has("error"):
		last_error = me
		return false
	var account := owner_of(api.base_url, str(me.get("display_name", "")))
	if save_owner != "" and save_owner != account:
		data = {}
		version = 0
		dirty = false
	save_owner = account
	_claimed_owner = account
	_claimed_token = api.token
	_write_local()
	return true


func _get_remote() -> Dictionary:
	var reply: Dictionary = await api.request(HTTPClient.METHOD_GET, "/apps/%s/save" % APP)
	if reply.has("error"):
		return reply
	var remote_data: Variant = reply.get("data", {})
	return {"version": int(reply.get("version", 0)), "data": remote_data if remote_data is Dictionary else {}}


func _put() -> Dictionary:
	return await api.request(HTTPClient.METHOD_PUT, "/apps/%s/save" % APP, {"version": version, "data": data})


func _read_local() -> void:
	if not FileAccess.file_exists(local_path):
		return
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(local_path))
	if not parsed is Dictionary:
		return
	var saved_data: Variant = parsed.get("data", {})
	data = saved_data if saved_data is Dictionary else {}
	version = int(parsed.get("version", 0))
	dirty = bool(parsed.get("dirty", false))
	save_owner = str(parsed.get("owner", ""))


func _write_local() -> void:
	var file := FileAccess.open(local_path, FileAccess.WRITE)
	if file == null:
		push_error("Could not write %s (%s)." % [local_path, error_string(FileAccess.get_open_error())])
		return
	file.store_string(JSON.stringify({"version": version, "dirty": dirty, "owner": save_owner, "data": data}))
