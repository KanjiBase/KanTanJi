extends Control
## The shrine, minimal for now: the bamboo balance and the server's shop list, where buying goes
## through Shop (the full shrine with charms and rituals comes later).

var main: Node

var _balance: Label
var _list: VBoxContainer
var _message: Label


func _ready() -> void:
	UiTheme.fill_screen(self)
	UiTheme.paper(self)
	var shrine := Sprite2D.new()
	shrine.texture = Assets.texture(&"shrine.base")
	shrine.centered = false
	shrine.offset = -Assets.anchor(&"shrine.base")
	shrine.position = Vector2(360, 820)
	add_child(shrine)
	var title := UiTheme.title_label(tr("shrine.title"), 96, UiTheme.INK)
	title.position = Vector2(100, 40)
	add_child(title)
	var icon := TextureRect.new()
	icon.texture = Assets.texture(&"ui.icon.bamboo")
	icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	icon.position = Vector2(100, 200)
	icon.size = Vector2(72, 72)
	add_child(icon)
	_balance = UiTheme.label("…", 52, UiTheme.BAMBOO, 6)
	_balance.position = Vector2(186, 198)
	add_child(_balance)
	var scroll := ScrollContainer.new()
	scroll.position = Vector2(760, 60)
	scroll.size = Vector2(1100, 880)
	add_child(scroll)
	_list = VBoxContainer.new()
	_list.add_theme_constant_override(&"separation", 10)
	_list.custom_minimum_size = Vector2(1080, 0)
	scroll.add_child(_list)
	_message = UiTheme.label("", 30, UiTheme.VERMILION)
	_message.position = Vector2(100, 300)
	_message.size = Vector2(620, 120)
	_message.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	add_child(_message)
	var back := UiTheme.button(tr("common.back"), 34)
	UiTheme.secondary_button(back)
	back.position = Vector2(100, 960)
	back.size = Vector2(260, 84)
	back.pressed.connect(func() -> void: main.go_title())
	add_child(back)
	_load(true)


static func bamboo(balances: Variant) -> int:
	if balances is Array:
		for b: Variant in balances:
			if b is Dictionary and str(b.get("currency", "")) == "bamboo":
				return int(b.get("amount", 0))
	return 0


func _load(refresh: bool) -> void:
	var catalogue: Dictionary = await Shop.catalogue(refresh)
	if catalogue.has("error"):
		_message.text = ErrorText.describe(catalogue)
		return
	_balance.text = str(bamboo(catalogue.get("balances", [])))
	for c: Node in _list.get_children():
		c.queue_free()
	for raw: Variant in catalogue.get("items", []):
		_list.add_child(_row(raw))


func _row(item: Dictionary) -> Control:
	var row := PanelContainer.new()
	var box := HBoxContainer.new()
	box.add_theme_constant_override(&"separation", 20)
	row.add_child(box)
	var name := UiTheme.label(str(item.get("name", item.get("id", ""))), 30, UiTheme.INK)
	name.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	name.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	box.add_child(name)
	var owned: int = int(item.get("owned", 0))
	if owned > 0:
		box.add_child(UiTheme.label(tr("shrine.owned") % owned, 28, UiTheme.BAMBOO))
	var buy := UiTheme.button(tr("shrine.buy") % int(item.get("price", 0)), 28)
	buy.custom_minimum_size = Vector2(220, 70)
	buy.disabled = str(item.get("kind", "")) == "permanent" and owned > 0
	buy.pressed.connect(_buy.bind(str(item.get("id", "")), buy))
	box.add_child(buy)
	return row


func _buy(item_id: String, button: Button) -> void:
	button.disabled = true
	var reply: Dictionary = await Shop.buy(item_id)
	if reply.has("error"):
		var status: int = int(reply["error"])
		_message.text = tr("shrine.cannot_buy") if status == 409 else ErrorText.describe(reply)
		button.disabled = false
		return
	_message.text = ""
	_load(true)
