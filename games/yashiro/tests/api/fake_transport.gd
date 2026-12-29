extends ApiTransport
## A scripted server: replies queued per method and path, every request recorded.

const PREFIX := "/api/ext/v1"

## Each request: {method, url, path, headers, body (parsed JSON or null)}.
var requests: Array[Dictionary] = []
## Requests no queued reply matched.
var unexpected: Array[String] = []
## Frames each reply waits, so a test can act while a request is on its way.
var delay_frames: int = 0

var _replies: Array[Dictionary] = []


func reply(method: int, path: String, status: int, body: Variant = null, headers: PackedStringArray = PackedStringArray()) -> void:
	var text: String = "" if body == null else (body if body is String else JSON.stringify(body))
	_replies.append({"method": method, "path": path, "reply": {"status": status, "headers": headers, "body": text}})


func fail(method: int, path: String, detail: String = "offline") -> void:
	_replies.append({"method": method, "path": path, "reply": {"status": NETWORK_ERROR, "detail": detail}})


## The request never left this device, as when HTTPRequest.request() itself fails.
func fail_unsent(method: int, path: String, detail: String = "could not send") -> void:
	_replies.append({"method": method, "path": path, "reply": {"status": NETWORK_ERROR, "detail": detail, "sent": false}})


func send(method: int, url: String, headers: PackedStringArray, body: String) -> Dictionary:
	var at := url.find(PREFIX)
	var path := url.substr(at + PREFIX.length()) if at >= 0 else url
	requests.append({
		"method": method, "url": url, "path": path, "headers": headers,
		"body": JSON.parse_string(body) if body != "" else null,
	})
	for i in delay_frames:
		await (Engine.get_main_loop() as SceneTree).process_frame
	for i in _replies.size():
		var queued: Dictionary = _replies[i]
		if queued["method"] == method and queued["path"] == path:
			_replies.remove_at(i)
			return queued["reply"]
	unexpected.append("%d %s" % [method, path])
	return {"status": 500, "headers": PackedStringArray(), "body": JSON.stringify({"detail": "no fake reply"})}


func paths() -> Array[String]:
	var out: Array[String] = []
	for r in requests:
		out.append(r["path"])
	return out


func header(index: int, name: String) -> String:
	for line: String in requests[index]["headers"]:
		if line.to_lower().begins_with(name.to_lower() + ":"):
			return line.substr(name.length() + 1).strip_edges()
	return ""
