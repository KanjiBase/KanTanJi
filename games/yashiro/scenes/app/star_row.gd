class_name StarRow extends Control
## Three stars, `stars` of them lit (ui.star.on / ui.star.off), side by side in the row's height.

var stars: int = 0:
	set(value):
		stars = value
		queue_redraw()

var _on: Texture2D = Assets.texture(&"ui.star.on")
var _off: Texture2D = Assets.texture(&"ui.star.off")


func _draw() -> void:
	var side: float = minf(size.y, size.x / 3.3)
	for i: int in 3:
		draw_texture_rect(_on if i < stars else _off, Rect2(Vector2(i * side * 1.1, (size.y - side) / 2.0), Vector2(side, side)), false)
