class_name HttpTransport
extends ApiTransport
## One HTTPRequest node per request, so prefetches run side by side.

var timeout := 15.0
var _host: Node


func _init(host: Node) -> void:
	_host = host


func send(method: int, url: String, headers: PackedStringArray, body: String) -> Dictionary:
	var http := HTTPRequest.new()
	http.timeout = timeout
	_host.add_child(http)
	var err := http.request(url, headers, method as HTTPClient.Method, body)
	if err != OK:
		http.queue_free()
		return {"status": NETWORK_ERROR, "detail": "%s (%s)" % [tr("CLIENT_SEND_FAILED"), error_string(err)], "sent": false}
	var completed: Array = await http.request_completed
	http.queue_free()
	var result: int = completed[0]
	if result != HTTPRequest.RESULT_SUCCESS:
		return {"status": NETWORK_ERROR, "detail": _describe(result)}
	var raw: PackedByteArray = completed[3]
	return {"status": completed[1], "headers": completed[2], "body": raw.get_string_from_utf8()}


static func _describe(result: int) -> String:
	match result:
		HTTPRequest.RESULT_TIMEOUT:
			return TranslationServer.translate("CLIENT_TIMEOUT")
		HTTPRequest.RESULT_CANT_CONNECT, HTTPRequest.RESULT_CANT_RESOLVE, HTTPRequest.RESULT_CONNECTION_ERROR:
			return TranslationServer.translate("CLIENT_UNREACHABLE")
		HTTPRequest.RESULT_TLS_HANDSHAKE_ERROR:
			return TranslationServer.translate("CLIENT_BAD_CERTIFICATE")
		_:
			return "%s (%d)" % [TranslationServer.translate("CLIENT_REQUEST_FAILED"), result]
