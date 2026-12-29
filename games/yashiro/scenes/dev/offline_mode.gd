class_name OfflineMode extends RefCounted
## Dev/offline mode: the game talks to OfflineTransport instead of a server. Turned on by the
## command line (`godot --path games/yashiro -- --offline`) or, in debug builds only, by the dev
## setting "offline". Never on by itself in an export.

const FLAG: String = "--offline"
const SAVE_PATH: String = "user://save_offline.json"
const BASE_URL: String = "http://offline.invalid"

static var transport: OfflineTransport


static func requested(args: PackedStringArray, debug_build: bool, dev_setting: bool) -> bool:
	return args.has(FLAG) or (debug_build and dev_setting)


static func is_on() -> bool:
	return transport != null


## Points Api at the offline server. The real token and save file are left alone.
static func enable() -> void:
	if transport == null:
		transport = OfflineTransport.new()
	transport.language = GameSettings.language()
	Api.transport = transport
	Api.base_url = BASE_URL
	Api.token = "offline"
	SaveGame.local_path = SAVE_PATH
