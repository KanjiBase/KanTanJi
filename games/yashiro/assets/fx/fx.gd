extends Node2D
## A particle effect from assets/fx. It loops (for previews and lasting states such as frost)
## unless one_shot is set before it enters the tree; then it bursts once and frees itself.
## An effect with a Glyph label (the shield shatter) shows `glyph` flying out of the burst.

@export var one_shot := false
@export var glyph := ""

const GLYPH_RISE := 70.0
const GLYPH_TIME := 0.7


func _ready() -> void:
	var longest := 0.0
	for child in get_children():
		if child is CPUParticles2D:
			var p := child as CPUParticles2D
			p.one_shot = one_shot
			p.emitting = true
			longest = maxf(longest, p.lifetime * (1.0 + p.randomness))
	var label := get_node_or_null(^"Glyph") as Label
	if label != null:
		label.add_theme_font_override(&"font", Assets.font(&"brush"))
		if glyph != "":
			label.text = glyph
		_fly(label)
	if one_shot:
		await get_tree().create_timer(maxf(longest, GLYPH_TIME if label else 0.0)).timeout
		queue_free()


func _fly(label: Label) -> void:
	var start := label.position
	var tw := create_tween().set_loops(1 if one_shot else 0)  # 0 loops forever
	label.pivot_offset = label.size / 2.0
	tw.tween_callback(func() -> void:
		label.position = start
		label.scale = Vector2(0.6, 0.6)
		label.modulate.a = 1.0)
	tw.tween_property(label, ^"scale", Vector2(1.25, 1.25), GLYPH_TIME * 0.35).set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	tw.parallel().tween_property(label, ^"position:y", start.y - GLYPH_RISE, GLYPH_TIME).set_ease(Tween.EASE_OUT)
	tw.parallel().tween_property(label, ^"modulate:a", 0.0, GLYPH_TIME * 0.5).set_delay(GLYPH_TIME * 0.5)
	if not one_shot:
		tw.tween_interval(0.5)
