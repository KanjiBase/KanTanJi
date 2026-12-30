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


var _title: Label
var _intro: Label
var _server_label: Label
var _back: Button

const MARGIN: float = 96.0


## Where each part goes, from the viewport size: a column as wide as the screen allows, the code
## in the middle of what is left.
static func layout_rects(screen: Vector2) -> Dictionary:
	var w: float = screen.x - 2 * MARGIN
	var field_w: float = minf(900.0, w - 420.0)
	var mid: float = maxf(490.0, screen.y * 0.45)
	return {
		"title": Rect2(MARGIN, 40, w, 120),
		"intro": Rect2(MARGIN, 190, w, 100),
		"server_label": Rect2(MARGIN, 310, w, 44),
		"server": Rect2(MARGIN, 360, field_w, 84),
		"start": Rect2(MARGIN + field_w + 30, 360, 380, 84),
		"code": Rect2(MARGIN, mid, w, 200),
		"link": Rect2(MARGIN, mid + 210, w, 110),
		"state": Rect2(MARGIN, mid + 330, w, 60),
		"back": Rect2(MARGIN, screen.y - 48 - 84, 260, 84),
	}


func _ready() -> void:
	UiTheme.fill_screen(self)
	UiTheme.paper(self)
	_title = UiTheme.title_label(tr("connect.title"), 96, UiTheme.INK)
	add_child(_title)
	_intro = UiTheme.label(tr("connect.intro"), 32, UiTheme.INDIGO)
	_intro.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	add_child(_intro)
	_server_label = UiTheme.label(tr("connect.server"), 30)
	add_child(_server_label)
	_server = LineEdit.new()
	_server.text = GameSettings.server()
	_server.add_theme_font_size_override(&"font_size", 36)
	_server.virtual_keyboard_type = LineEdit.KEYBOARD_TYPE_URL
	add_child(_server)
	_start = UiTheme.button(tr("connect.get_code"), 36)
	_start.pressed.connect(_on_start)
	add_child(_start)
	_code = UiTheme.label("", 150, UiTheme.VERMILION, 12)
	_code.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	add_child(_code)
	_link = UiTheme.label("", 34, UiTheme.INK)
	_link.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_link.autowrap_mode = TextServer.AUTOWRAP_ARBITRARY
	add_child(_link)
	_state = UiTheme.label("", 34, UiTheme.INDIGO)
	_state.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	add_child(_state)
	_back = UiTheme.button(tr("common.back"), 34)
	UiTheme.secondary_button(_back)
	_back.pressed.connect(_on_back)
	add_child(_back)
	layout(get_viewport_rect().size)
	get_viewport().size_changed.connect(func() -> void: layout(get_viewport_rect().size))


func layout(screen: Vector2) -> void:
	size = screen
	var r: Dictionary = layout_rects(screen)
	var parts: Dictionary = {"title": _title, "intro": _intro, "server_label": _server_label, "server": _server,
		"start": _start, "code": _code, "link": _link, "state": _state, "back": _back}
	for key: String in parts:
		var c: Control = parts[key]
		c.position = (r[key] as Rect2).position
		c.size = (r[key] as Rect2).size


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
