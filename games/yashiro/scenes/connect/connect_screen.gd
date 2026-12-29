extends Control
## Connecting to KanTanJi with a device code (docs/ext-api.md "Connecting a game"): the server
## address (a phone needs one), the code shown big with the link that opens it in Settings, and
## the state of the approval.

var main: Node

var _server: LineEdit
var _start: Button
var _code: Label
var _link: Label
var _state: Label
var _busy: bool = false


func _ready() -> void:
	UiTheme.fill_screen(self)
	UiTheme.paper(self)
	var title := UiTheme.title_label(tr("connect.title"), 96, UiTheme.INK)
	title.position = Vector2(120, 50)
	add_child(title)
	var intro := UiTheme.label(tr("connect.intro"), 32, UiTheme.INDIGO)
	intro.position = Vector2(124, 200)
	intro.size = Vector2(1500, 90)
	intro.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	add_child(intro)

	add_child(_at(UiTheme.label(tr("connect.server"), 30), Vector2(124, 320)))
	_server = LineEdit.new()
	_server.text = GameSettings.server()
	_server.position = Vector2(120, 366)
	_server.size = Vector2(900, 84)
	_server.add_theme_font_size_override(&"font_size", 36)
	_server.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_URL
	add_child(_server)
	_start = UiTheme.button(tr("connect.get_code"), 36)
	_start.position = Vector2(1050, 366)
	_start.size = Vector2(380, 84)
	_start.pressed.connect(_on_start)
	add_child(_start)

	_code = UiTheme.label("", 150, UiTheme.VERMILION, 12)
	_code.position = Vector2(120, 490)
	_code.size = Vector2(1680, 200)
	_code.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	add_child(_code)
	_link = UiTheme.label("", 34, UiTheme.INK)
	_link.position = Vector2(120, 700)
	_link.size = Vector2(1680, 110)
	_link.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_link.autowrap_mode = TextServer.AUTOWRAP_ARBITRARY
	add_child(_link)
	_state = UiTheme.label("", 34, UiTheme.INDIGO)
	_state.position = Vector2(120, 830)
	_state.size = Vector2(1680, 60)
	_state.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	add_child(_state)

	var back := UiTheme.button(tr("common.back"), 34)
	UiTheme.secondary_button(back)
	back.position = Vector2(120, 950)
	back.size = Vector2(260, 84)
	back.pressed.connect(_on_back)
	add_child(back)


## The link that opens KanTanJi's Settings with the code filled in.
static func link_for(server: String, code: String) -> String:
	return "%s/?connect=%s#/settings" % [Api.normalize_base_url(server), code]


## Why a code stopped working (the poll's 410 reason), or plain "expired" for a reason we do not name.
static func gone_text(reason: String) -> String:
	var key: String = "connect.gone." + reason
	var text: String = TranslationServer.translate(key)
	return text if reason != "" and text != key else TranslationServer.translate("connect.expired")


func _on_start() -> void:
	if _busy:
		return
	_busy = true
	_start.disabled = true
	_state.text = tr("connect.asking")
	_code.text = ""
	_link.text = ""
	var server: String = _server.text.strip_edges()
	GameSettings.change("server", server)
	var reply: Dictionary = await Connect.start(server, tr("connect.device_name") % OS.get_model_name())
	if is_cancelled(reply):
		return
	if reply.has("error"):
		_state.text = ErrorText.describe(reply)
		_done()
		return
	var code: String = str(reply["user_code"])
	_code.text = code
	_link.text = tr("connect.open") % link_for(server, code)
	_state.text = tr("connect.waiting")
	var result: Dictionary = await Connect.poll_until_done()
	if is_cancelled(result):
		return
	match str(result.get("status", "")):
		"approved":
			_state.text = tr("connect.approved")
			await get_tree().create_timer(0.8).timeout
			await SaveGame.load_save()
			main.go_maps()
			return
		"denied":
			_state.text = tr("connect.denied")
		"expired":
			_state.text = gone_text(str(result.get("reason", "")))
		_:
			_state.text = ErrorText.describe(result)
	_code.text = ""
	_link.text = ""
	_done()


## The player backed out: the code is dropped so nothing keeps polling for it.
func _on_back() -> void:
	Connect.cancel()
	main.go_title()


## A wait that a newer start, a cancel or a sign-out ended; whoever ended it says what happens next.
static func is_cancelled(reply: Dictionary) -> bool:
	return str(reply.get("status", "")) == "cancelled"


func _done() -> void:
	_busy = false
	_start.disabled = false


static func _at(c: Control, p: Vector2) -> Control:
	c.position = p
	return c
