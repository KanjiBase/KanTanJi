extends Node
## Autoload Api: every call to KanTanJi's external API (docs/ext-api.md) goes through request().
## Nothing else in the game builds URLs.
##
## request() never throws. A reply that is not 2xx becomes {"error": status, "detail": "…"}
## (status ApiTransport.NETWORK_ERROR when no reply came), plus "retry_after" (seconds) on 429
## and "body" when the server sent a JSON object. A 2xx JSON array comes back as {"items": […]}.

signal unauthorized

const PREFIX := "/api/ext/v1"

## The server's origin. Set with or without a scheme or the /api/ext/v1 suffix; kept normalised.
var base_url: String = "":
	set(value):
		base_url = normalize_base_url(value)

## A personal token (ktj_…) or, on the web, the KanTanJi app's own sign-in.
var token: String = ""

var transport: ApiTransport


func _init() -> void:
	transport = HttpTransport.new(self)


func request(method: int, path: String, body: Variant = null) -> Dictionary:
	if base_url == "":
		return {"error": ApiTransport.NETWORK_ERROR, "detail": "No server chosen."}
	var headers := PackedStringArray(["Accept: application/json"])
	var payload := ""
	if body != null:
		headers.append("Content-Type: application/json")
		payload = JSON.stringify(body)
	if token != "":
		headers.append("Authorization: Bearer " + token)
	var reply: Dictionary = await transport.send(method, base_url + PREFIX + path, headers, payload)
	return _interpret(reply)


func _interpret(reply: Dictionary) -> Dictionary:
	var status: int = reply.get("status", ApiTransport.NETWORK_ERROR)
	if status == ApiTransport.NETWORK_ERROR:
		return {"error": status, "detail": str(reply.get("detail", "No reply from the server."))}
	var text: String = reply.get("body", "")
	var parsed: Variant = _parse_json(text)
	if status >= 200 and status < 300:
		if parsed is Dictionary:
			return parsed
		if parsed is Array:
			return {"items": parsed}
		if text.strip_edges() == "":
			return {}
		return {"error": status, "detail": "The server's reply was not JSON."}
	var error := {"error": status, "detail": _detail(parsed, status)}
	if parsed is Dictionary:
		error["body"] = parsed
	if status == 429:
		var after := _header(reply.get("headers", PackedStringArray()), "retry-after")
		if after.is_valid_int():
			error["retry_after"] = after.to_int()
	if status == 401:
		unauthorized.emit()
	return error


## null for an empty or non-JSON body (a proxy's HTML error page), without logging an error.
static func _parse_json(text: String) -> Variant:
	var json := JSON.new()
	return json.data if text.strip_edges() != "" and json.parse(text) == OK else null


static func _detail(parsed: Variant, status: int) -> String:
	if parsed is Dictionary and parsed.has("detail"):
		var detail: Variant = parsed["detail"]
		# FastAPI's own validation errors carry a list here, not a sentence.
		return detail if detail is String else JSON.stringify(detail)
	return "HTTP %d" % status


static func _header(headers: PackedStringArray, name: String) -> String:
	for line in headers:
		var colon := line.find(":")
		if colon > 0 and line.substr(0, colon).strip_edges().to_lower() == name:
			return line.substr(colon + 1).strip_edges()
	return ""


## "kantanji.example/" -> "https://kantanji.example"; a local server gets http.
static func normalize_base_url(value: String) -> String:
	var url := value.strip_edges()
	while url.ends_with("/"):
		url = url.left(-1)
	if url.ends_with(PREFIX):
		url = url.left(-PREFIX.length())
	while url.ends_with("/"):
		url = url.left(-1)
	if url == "" or url.contains("://"):
		return url
	var local := url.begins_with("localhost") or url.begins_with("127.0.0.1")
	return ("http://" if local else "https://") + url
