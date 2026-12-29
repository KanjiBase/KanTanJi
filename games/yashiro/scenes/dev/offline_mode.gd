class_name OfflineMode extends RefCounted
## Dev/offline mode: the game talks to OfflineTransport instead of a server. Turned on, in debug
## builds only, by the command line (`godot --path games/yashiro -- --offline`) or the dev setting
## "offline". An exported release build ignores both, so a player cannot get a fake balance.

const FLAG: String = "--offline"
const SAVE_PATH: String = "user://save_offline.json"
const BASE_URL: String = "http://offline.invalid"

static var transport: OfflineTransport


static func requested(args: PackedStringArray, debug_build: bool, dev_setting: bool) -> bool:
	return debug_build and (args.has(FLAG) or dev_setting)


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
