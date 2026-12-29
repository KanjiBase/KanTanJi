class_name ShrineView extends Control
## Your shrine as a little scene: the hall (shrine.base) on its ground with the upgrades you own
## around it (torii, stone lanterns, komainu, sakura), scaled to the rect it is given.

## Upgrade id → where it stands, as a share of the view (x) and of the ground line (y), and its
## scale against the hall. Behind the hall first, so the draw order is back to front.
const PLACES: Array = [
	["shrine.sakura", Vector2(0.20, 0.92), 1.05],
	["shrine.base", Vector2(0.56, 0.90), 1.0],
	["shrine.lanterns", Vector2(0.86, 0.97), 0.62],
	["shrine.torii", Vector2(0.30, 1.0), 0.95],
	["shrine.komainu", Vector2(0.72, 1.0), 0.55],
]
const HALL_SHARE: float = 0.62

var owned: PackedStringArray = PackedStringArray():
	set(value):
		owned = value
		queue_redraw()


func _draw() -> void:
	var sky := Rect2(Vector2.ZERO, Vector2(size.x, size.y * 0.78))
	draw_rect(sky, UiTheme.WASHI.darkened(0.06))
	draw_circle(Vector2(size.x * 0.8, size.y * 0.22), size.y * 0.11, UiTheme.SAKURA.lightened(0.2))
	draw_rect(Rect2(Vector2(0, size.y * 0.78), Vector2(size.x, size.y * 0.22)), UiTheme.BAMBOO.darkened(0.15))
	draw_rect(Rect2(Vector2(0, size.y * 0.78), Vector2(size.x, 6)), UiTheme.INK, true)
	var hall: Texture2D = Assets.texture(&"shrine.base")
	var unit: float = size.y * HALL_SHARE / maxf(1.0, hall.get_size().y)
	for place: Array in PLACES:
		var id: StringName = StringName(place[0])
		if id != &"shrine.base" and not owned.has(String(id)):
			continue
		var tex: Texture2D = Assets.texture(id)
		var scale: float = unit * float(place[2])
		var ground := Vector2(size.x * (place[1] as Vector2).x, size.y * 0.78 * (place[1] as Vector2).y + size.y * 0.06)
		var anchor: Vector2 = Assets.anchor(id) if Assets.anchor(id) != Vector2.ZERO else tex.get_size() * Vector2(0.5, 1.0)
		draw_texture_rect(tex, Rect2(ground - anchor * scale, tex.get_size() * scale), false)
