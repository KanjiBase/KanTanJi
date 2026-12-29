class_name Board extends Node2D
## The map as drawn from content/maps: tiled ground, the paths, props scattered where nothing
## walks or is built, the torii and shrine at the path's end, and on a night map the dark with
## lantern light and drifting fog. `entities` is the y-sorted layer towers, yokai and props share.

const SIZE := Vector2(1920, 1080)
const PATH_WIDTH: float = 100.0
## Props per map: [id, how many, scale]. Placed by a seeded scatter, so a map looks the same each run.
const PROPS: Dictionary = {
	"bamboo_grove": [["map.prop.bamboo", 16, 0.62], ["map.prop.grass", 18, 0.9], ["map.prop.rock", 5, 0.6]],
	"mountain_pass": [["map.prop.pine", 14, 0.6], ["map.prop.rock", 9, 0.7], ["map.prop.grass", 10, 0.85]],
	"castle_town": [["map.prop.house", 6, 0.55], ["map.prop.pine", 7, 0.55], ["map.prop.grass", 10, 0.85], ["map.prop.rock", 4, 0.6]],
}
const PATH_TEXTURE: Dictionary = {"castle_town": &"map.path.stone"}
const NIGHT_TINT := Color("#5a6894")
const LANTERN_COLOR := Color("#ffcf7a")
## Ground drawn past the map's edges, so a wide or tall screen never shows the void.
const BLEED: float = 720.0
## Fog drift (ARCHITECTURE.md "Assets", night): px/s, wrapped every tile.
const FOG_SPEED: float = 45.0
const FOG_WRAP: float = 512.0

var entities: Node2D
var shrine_position: Vector2 = Vector2.ZERO
var night: bool = false

var _paths: Array[PackedVector2Array] = []
var _pads: Array[Vector2] = []
var _fog: TextureRect
var _fog_x: float = 0.0


func build(map: Dictionary) -> void:
	night = bool(map.get("night", false))
	var id: String = str(map.get("id", ""))
	for raw: Variant in map["paths"]:
		var pts := PackedVector2Array()
		for p: Variant in raw:
			pts.append(Vector2(float(p[0]), float(p[1])))
		_paths.append(pts)
	for pad: Variant in map["pads"]:
		_pads.append(Vector2(float(pad["x"]), float(pad["y"])))
	var s: Array = map.get("shrine", [SIZE.x - 60, SIZE.y / 2])
	shrine_position = Vector2(float(s[0]), float(s[1]))

	var ground := TextureRect.new()
	ground.texture = Assets.texture(StringName("map.%s.ground" % id))
	ground.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	ground.stretch_mode = TextureRect.STRETCH_TILE
	ground.position = Vector2(-BLEED, -BLEED)
	ground.size = SIZE + Vector2(BLEED, BLEED) * 2.0
	ground.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(ground)
	var path_tex: Texture2D = Assets.texture(PATH_TEXTURE.get(id, &"map.path.dirt"))
	var drawn: Array[PackedVector2Array] = []
	for pts: PackedVector2Array in _paths:
		drawn.append(_from_off_screen(pts))
	for pts: PackedVector2Array in drawn:
		var edge := Line2D.new()
		edge.points = pts
		edge.width = PATH_WIDTH + 16.0
		edge.default_color = Color(UiTheme.INK, 0.28)
		edge.joint_mode = Line2D.LINE_JOINT_ROUND
		add_child(edge)
	for pts: PackedVector2Array in drawn:
		var line := Line2D.new()
		line.points = pts
		line.width = PATH_WIDTH
		line.texture = path_tex
		line.texture_mode = Line2D.LINE_TEXTURE_TILE
		line.texture_repeat = CanvasItem.TEXTURE_REPEAT_ENABLED
		line.joint_mode = Line2D.LINE_JOINT_ROUND
		add_child(line)

	if night:
		_fog = TextureRect.new()
		_fog.texture = Assets.texture(&"map.fog")
		_fog.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		_fog.stretch_mode = TextureRect.STRETCH_TILE
		_fog.position = Vector2(-BLEED, -BLEED)
		_fog.size = SIZE + Vector2(BLEED * 2.0 + FOG_WRAP, BLEED * 2.0)
		_fog.modulate = Color(1, 1, 1, 0.55)
		_fog.mouse_filter = Control.MOUSE_FILTER_IGNORE
		add_child(_fog)
	entities = Node2D.new()
	entities.y_sort_enabled = true
	add_child(entities)
	_scatter(id)
	_shrine(map)
	if night:
		_night(map)


## The path as drawn: its first leg runs on past the screen's edge, so it never ends in mid-air.
static func _from_off_screen(pts: PackedVector2Array) -> PackedVector2Array:
	var out := pts.duplicate()
	if pts.size() >= 2:
		out.insert(0, pts[0] + (pts[0] - pts[1]).normalized() * BLEED)
	return out


func paths() -> Array[PackedVector2Array]:
	return _paths


## Distance from a point to the nearest path.
func path_distance(at: Vector2) -> float:
	var best: float = INF
	for pts: PackedVector2Array in _paths:
		for i: int in range(1, pts.size()):
			var q: Vector2 = Geometry2D.get_closest_point_to_segment(at, pts[i - 1], pts[i])
			best = minf(best, q.distance_to(at))
	return best


func _scatter(id: String) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(id)
	var taken: Array[Vector2] = []
	for spec: Array in PROPS.get(id, []):
		var placed: int = 0
		var tries: int = 0
		while placed < int(spec[1]) and tries < 400:
			tries += 1
			var at := Vector2(rng.randf_range(30, SIZE.x - 30), rng.randf_range(60, SIZE.y - 20))
			if path_distance(at) < PATH_WIDTH * 0.95 or _near(at, _pads, 120.0) or _near(at, taken, 70.0):
				continue
			if at.distance_to(shrine_position) < 240.0:
				continue
			taken.append(at)
			placed += 1
			var sc: float = float(spec[2]) * rng.randf_range(0.85, 1.15)
			var spr := _sprite(StringName(spec[0]), at, sc)
			spr.flip_h = rng.randf() < 0.5


func _shrine(map: Dictionary) -> void:
	var main_path: PackedVector2Array = _paths[0]
	var n: int = main_path.size()
	var dir: Vector2 = (main_path[n - 1] - main_path[n - 2]).normalized()
	var gate_at: Vector2 = shrine_position - dir * 170.0
	_sprite(&"map.prop.torii", gate_at + Vector2(0, 40), 0.5)
	var base: Vector2 = shrine_position + Vector2(-20, -10)
	if base.x > SIZE.x - 90.0:
		base.x = SIZE.x - 90.0
	_sprite(&"shrine.base", base, 0.48)
	for lantern: Variant in map.get("lanterns", []):
		var at := Vector2(float(lantern[0]), float(lantern[1]))
		_sprite(&"map.prop.lantern", at + Vector2(-70, -60), 0.55)


## Dark, with each lantern (and the shrine) a light and an additive, unshaded glow over it.
func _night(map: Dictionary) -> void:
	var dark := CanvasModulate.new()
	dark.color = NIGHT_TINT
	add_child(dark)
	var point: Texture2D = Assets.texture(&"light.point")
	var glow: Texture2D = Assets.texture(&"light.lantern")
	var additive := CanvasItemMaterial.new()
	additive.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	additive.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	var spots: Array[Vector2] = []
	for lantern: Variant in map.get("lanterns", []):
		spots.append(Vector2(float(lantern[0]), float(lantern[1])) + Vector2(-70, -110))
	spots.append(shrine_position + Vector2(-20, -90))
	for at: Vector2 in spots:
		var light := PointLight2D.new()
		light.texture = point
		light.color = LANTERN_COLOR
		light.energy = 1.3
		light.texture_scale = 1.6
		light.position = at
		add_child(light)
		var halo := Sprite2D.new()
		halo.texture = glow
		halo.material = additive
		halo.position = at
		halo.scale = Vector2(0.8, 0.8)
		add_child(halo)


func _process(delta: float) -> void:
	if _fog == null:
		return
	_fog_x = fmod(_fog_x + FOG_SPEED * delta, FOG_WRAP)
	_fog.position.x = -BLEED - _fog_x


func _sprite(id: StringName, ground: Vector2, sc: float) -> Sprite2D:
	var spr := Sprite2D.new()
	spr.texture = Assets.texture(id)
	spr.centered = false
	spr.offset = -Assets.anchor(id)
	spr.position = ground
	spr.scale = Vector2(sc, sc)
	entities.add_child(spr)
	return spr


static func _near(at: Vector2, points: Array[Vector2], radius: float) -> bool:
	for p: Vector2 in points:
		if p.distance_to(at) < radius:
			return true
	return false
