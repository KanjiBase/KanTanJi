class_name ApiTransport
extends RefCounted
## How Api sends one HTTP request. HttpTransport talks to the network; tests swap in a fake.
##
## send() is awaited and returns {"status": int, "headers": PackedStringArray, "body": String},
## or {"status": NETWORK_ERROR, "detail": String} when no reply came (offline, timeout), plus
## "sent": false when the request surely never left this device.

const NETWORK_ERROR := 0


func send(_method: int, _url: String, _headers: PackedStringArray, _body: String) -> Dictionary:
	return {"status": NETWORK_ERROR, "detail": "No transport.", "sent": false}
