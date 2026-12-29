class_name StarRow extends Control
## Three stars, `stars` of them filled (drawn, so no font needs a star glyph).

var stars: int = 0:
	set(value):
		stars = value
		queue_redraw()


func _draw() -> void:
	var r: float = minf(size.y / 2.0, size.x / 6.6)
	for i: int in 3:
		var c := Vector2(r * 1.1 + i * r * 2.2, size.y / 2.0)
		var pts := PackedVector2Array()
		for k: int in 10:
			var a: float = -PI / 2.0 + PI * k / 5.0
			pts.append(c + Vector2(cos(a), sin(a)) * (r if k % 2 == 0 else r * 0.45))
		draw_colored_polygon(pts, UiTheme.GOLD if i < stars else Color(UiTheme.INK, 0.35))
		pts.append(pts[0])
		draw_polyline(pts, UiTheme.INK, 3.0)
