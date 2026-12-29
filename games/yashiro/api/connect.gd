extends Node
## Autoload Connect: how the game gets its token (docs/ext-api.md "Connecting a game").
##
## On a phone or desktop: the device-code flow. The game shows a code, the learner approves it
## in KanTanJi, and the token is kept in user://auth.cfg, encrypted with a key made once per
## install. On the web, served by KanTanJi itself, the page's own sign-in is used instead.

signal connected

const APP := "yashiro"
const SCOPES: Array[String] = ["practice", "progress:read", "spend"]
const AUTH_PATH := "user://auth.cfg"
const KEY_PATH := "user://install.key"
const WEB_SESSION_KEY := "@kantanji/session"
const MAX_NAME_LENGTH := 60
## Added to the interval when the server says we polled too fast, as OAuth's slow_down does.
const SLOW_DOWN_SECONDS := 5.0
const CANCELLED := {"status": "cancelled"}

var api: Node
var auth_path: String = AUTH_PATH
var key_path: String = KEY_PATH
## The code the learner types in KanTanJi, while a connection is being approved.
var user_code: String = ""

var _device_code: String = ""
## The server the code was asked from; it becomes Api's only once the code is approved.
var _server: String = ""
## Bumped whenever the code changes hands, so a start() or poll loop that was overtaken while it
## awaited stops instead of acting on the newer code.
var _generation: int = 0
var _interval: float = 5.0
var _expires_in: float = 600.0


func _ready() -> void:
	if api == null:
		api = get_node("/root/Api")
	load_stored()


func is_connected_to_server() -> bool:
	return api.token != "" and api.base_url != ""


## What to tell the learner while the code waits for approval.
func instructions() -> String:
	return "Open KanTanJi Settings → Apps and enter the code %s" % user_code


## Asks the server for a code. A connection that works stays in use until the new one is
## approved, so a code that expires, is denied or cancelled leaves the game as it was.
## {"status": "cancelled"} when cancel(), sign_out() or another start() came first.
func start(server: String, device_name: String) -> Dictionary:
	cancel()
	var generation := _generation
	var reply: Dictionary = await api.request_at(server, HTTPClient.METHOD_POST, "/connect", {
		"app": APP, "name": device_name.strip_edges().left(MAX_NAME_LENGTH), "scopes": SCOPES,
	})
	if generation != _generation:
		return CANCELLED.duplicate()
	if reply.has("error"):
		return reply
	_server = api.normalize_base_url(server)
	_device_code = str(reply.get("device_code", ""))
	user_code = str(reply.get("user_code", ""))
	_interval = float(reply.get("interval", _interval))
	_expires_in = float(reply.get("expires_in", _expires_in))
	return {"user_code": user_code, "expires_in": int(_expires_in)}


## Polls every `interval` seconds until the code is approved, denied or expired. No reply from
## the server is not an answer, so polling goes on until the code would have expired.
## {"status": "cancelled"} when cancel(), sign_out(), start() or another poll_until_done() took
## over meanwhile; that loop then ends without another request and leaves the state alone.
func poll_until_done() -> Dictionary:
	_generation += 1
	var generation := _generation
	var waited := 0.0
	while _device_code != "" and waited < _expires_in:
		await _sleep(_interval)
		if generation != _generation:
			return CANCELLED.duplicate()
		waited += _interval
		var reply: Dictionary = await api.request_at(_server, HTTPClient.METHOD_POST, "/connect/poll", {"device_code": _device_code})
		if generation != _generation:
			return CANCELLED.duplicate()
		if reply.has("error"):
			match int(reply["error"]):
				ApiTransport.NETWORK_ERROR:
					continue
				429:
					_interval += SLOW_DOWN_SECONDS
					continue
				410:
					var reason: String = str(reply.get("body", {}).get("reason", ""))
					return _done({"status": "denied" if reason == "denied" else "expired"})
				_:
					return _done(reply)
		match str(reply.get("status", "")):
			"pending":
				continue
			"approved":
				api.base_url = _server
				api.token = str(reply.get("token", ""))
				_store()
				_done({})
				connected.emit()
				return {"status": "approved"}
			var other:
				return _done({"status": other})
	return _done({"status": "expired"})


## On the web: uses the KanTanJi sign-in of the page the game is served from, if there is one.
func from_web_page() -> bool:
	if not OS.has_feature("web"):
		return false
	var stored: Variant = JavaScriptBridge.eval(
		"(function(){try{return localStorage.getItem(%s)||''}catch(e){return ''}})()" % JSON.stringify(WEB_SESSION_KEY), true)
	var origin: Variant = JavaScriptBridge.eval("window.location.origin", true)
	return use_web_session(str(stored) if stored != null else "", str(origin) if origin != null else "")


## The page's stored session ({"token": …, "user": …}) and its origin; false when signed out.
func use_web_session(stored: String, origin: String) -> bool:
	var json := JSON.new()
	var parsed: Variant = json.data if stored != "" and json.parse(stored) == OK else null
	if not parsed is Dictionary or str(parsed.get("token", "")) == "" or origin == "":
		return false
	api.base_url = origin
	api.token = str(parsed["token"])
	connected.emit()
	return true


## Stops waiting for the code. The connection in use, if any, was never touched.
func cancel() -> void:
	_done({})


func sign_out() -> void:
	cancel()
	api.token = ""
	if FileAccess.file_exists(auth_path):
		DirAccess.remove_absolute(auth_path)


## Reads the token kept from an earlier connection; false when there is none it can read.
func load_stored() -> bool:
	if not FileAccess.file_exists(auth_path):
		return false
	var config := ConfigFile.new()
	if config.load_encrypted_pass(auth_path, _install_key()) != OK:
		return false
	var token := str(config.get_value("auth", "token", ""))
	var server := str(config.get_value("auth", "base_url", ""))
	if token == "" or server == "":
		return false
	api.base_url = server
	api.token = token
	return true


func _store() -> void:
	var config := ConfigFile.new()
	config.set_value("auth", "base_url", api.base_url)
	config.set_value("auth", "token", api.token)
	var err := config.save_encrypted_pass(auth_path, _install_key())
	if err != OK:
		push_error("Could not keep the token in %s (%s)." % [auth_path, error_string(err)])


func _install_key() -> String:
	if FileAccess.file_exists(key_path):
		var kept := FileAccess.get_file_as_string(key_path).strip_edges()
		if kept != "":
			return kept
	var key := Crypto.new().generate_random_bytes(32).hex_encode()
	var file := FileAccess.open(key_path, FileAccess.WRITE)
	if file == null:
		push_error("Could not write %s (%s)." % [key_path, error_string(FileAccess.get_open_error())])
	else:
		file.store_string(key)
	return key


func _done(result: Dictionary) -> Dictionary:
	_generation += 1
	_device_code = ""
	_server = ""
	user_code = ""
	return result


func _sleep(seconds: float) -> void:
	await get_tree().create_timer(seconds).timeout
