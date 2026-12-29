extends Node
## Autoload Api: every call to KanTanJi's external API (docs/ext-api.md) goes through request().
## Nothing else in the game builds URLs.
##
## request() never throws. A reply that is not 2xx becomes {"error": status, "detail": "…"}
## (status ApiTransport.NETWORK_ERROR when no reply came, with "sent": false when the request
## never left this device), plus "retry_after" (seconds) on 429
## and "body" when the server sent a JSON object. A 2xx JSON array comes back as {"items": […]}.

## The token was refused: the game is signed out of base_url.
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
	return await _send(base_url, token, method, path, body)


## A request to another server, without the token: connecting there while this one keeps working.
func request_at(server: String, method: int, path: String, body: Variant = null) -> Dictionary:
	return await _send(normalize_base_url(server), "", method, path, body)


func _send(server: String, bearer: String, method: int, path: String, body: Variant) -> Dictionary:
	if server == "":
		return {"error": ApiTransport.NETWORK_ERROR, "detail": tr("CLIENT_NO_SERVER"), "sent": false}
	var headers := PackedStringArray(["Accept: application/json"])
	var payload := ""
	if body != null:
		headers.append("Content-Type: application/json")
		payload = JSON.stringify(body)
	if bearer != "":
		headers.append("Authorization: Bearer " + bearer)
	var reply: Dictionary = await transport.send(method, server + PREFIX + path, headers, payload)
	var result := _interpret(reply)
	if result.get("error", -1) == 401 and bearer != "":
		unauthorized.emit()
	return result


func _interpret(reply: Dictionary) -> Dictionary:
	var status: int = reply.get("status", ApiTransport.NETWORK_ERROR)
	if status == ApiTransport.NETWORK_ERROR:
		var lost := {"error": status, "detail": str(reply.get("detail", tr("CLIENT_NO_REPLY")))}
		if reply.get("sent", true) == false:
			lost["sent"] = false
		return lost
	var text: String = reply.get("body", "")
	var parsed: Variant = _parse_json(text)
	if status >= 200 and status < 300:
		if parsed is Dictionary:
			return parsed
		if parsed is Array:
			return {"items": parsed}
		if text.strip_edges() == "":
			return {}
		return {"error": status, "detail": tr("CLIENT_NOT_JSON")}
	var error := {"error": status, "detail": _detail(parsed, status)}
	if parsed is Dictionary:
		error["body"] = parsed
	if status == 429:
		var after := _header(reply.get("headers", PackedStringArray()), "retry-after")
		if after.is_valid_int():
			error["retry_after"] = after.to_int()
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
	return "%s (HTTP %d)" % [TranslationServer.translate("CLIENT_HTTP_STATUS"), status]


static func _header(headers: PackedStringArray, name: String) -> String:
	for line in headers:
		var colon := line.find(":")
		if colon > 0 and line.substr(0, colon).strip_edges().to_lower() == name:
			return line.substr(colon + 1).strip_edges()
	return ""


## "kantanji.example/" -> "https://kantanji.example". Without a scheme, plain http only for this
## machine and the private network ranges, where a home server has no certificate.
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
	return ("http://" if _is_local_host(_host_of(url)) else "https://") + url


## The host of a URL without a scheme: everything before the first ':' or '/'.
static func _host_of(url: String) -> String:
	var end := url.length()
	for separator in [":", "/"]:
		var at := url.find(separator)
		if at >= 0:
			end = mini(end, at)
	return url.left(end).to_lower()


static func _is_local_host(host: String) -> bool:
	if host == "localhost":
		return true
	var parts := host.split(".")
	if parts.size() != 4:
		return false
	var octets: Array[int] = []
	for part in parts:
		if not part.is_valid_int() or part.to_int() < 0 or part.to_int() > 255:
			return false
		octets.append(part.to_int())
	return (octets[0] == 127 and octets[1] == 0 and octets[2] == 0 and octets[3] == 1) \
		or octets[0] == 10 \
		or (octets[0] == 172 and octets[1] >= 16 and octets[1] <= 31) \
		or (octets[0] == 192 and octets[1] == 168)
