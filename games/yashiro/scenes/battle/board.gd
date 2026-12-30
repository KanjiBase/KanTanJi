class_name Board extends Node2D
## The map as drawn from content/maps: tiled ground, the paths, a flying route as a dotted line in
## the air (it is no road), ice patches, props scattered where nothing walks or is built (plants
## sway), the torii and shrine at the path's end, and on a night map the dark with lantern light
## and drifting fog, which fireworks lighten. `entities` is the y-sorted layer towers, yokai and
## props share.

const SIZE := Vector2(1920, 1080)
const PATH_WIDTH: float = 100.0
## Props per map: [id, how many, scale], biggest first. Placed by a seeded scatter, so a map looks
## the same each run.
const PROPS: Dictionary = {
	"bamboo_grove": [["map.prop.bamboo", 16, 0.62], ["map.prop.grass", 18, 0.9], ["map.prop.rock", 5, 0.6]],
	"mountain_pass": [["map.prop.pine", 14, 0.6], ["map.prop.rock", 9, 0.7], ["map.prop.grass", 10, 0.85]],
	"castle_town": [["map.prop.house", 6, 0.55], ["map.prop.pine", 7, 0.55], ["map.prop.grass", 10, 0.85], ["map.prop.rock", 4, 0.6]],
	"festival_night": [["map.prop.yagura", 1, 0.5], ["map.prop.lantern_string", 4, 0.5], ["map.prop.chochin", 5, 0.5],
		["map.prop.pine", 4, 0.55], ["map.prop.grass", 10, 0.85]],
	"snow_temple": [["map.prop.snow_temple", 1, 0.55], ["map.prop.pine_snow", 12, 0.6], ["map.prop.toro_snow", 5, 0.55],
		["map.prop.rock", 6, 0.65]],
	"rashomon": [["map.prop.dead_tree", 6, 0.6], ["map.prop.house", 3, 0.5], ["map.prop.crow", 5, 0.55],
		["map.prop.rock", 6, 0.6], ["map.prop.grass", 8, 0.85]],
}
const PATH_TEXTURE: Dictionary = {"castle_town": &"map.path.stone", "rashomon": &"map.path.stone", "snow_temple": &"map.path.snow"}
## Plants with their own 4-frame sway loop (`<id>.sway`); grass bends by shader.
const SWAY_LOOPS: PackedStringArray = ["map.prop.bamboo", "map.prop.pine", "map.prop.pine_snow"]
const SWAYING: PackedStringArray = ["map.prop.grass"]
const FLY_DASH: float = 26.0
const FLY_GAP: float = 22.0
## Flyers are drawn this far above their route, which casts its shadow on the ground below.
const FLY_LIFT: float = 26.0
const SWAY_SHADER: String = """
shader_type canvas_item;
uniform float amount = 5.0;
uniform float height = 200.0;
void vertex() {
	float phase = MODEL_MATRIX[3].x * 0.013;
	float bend = clamp(-VERTEX.y / height, 0.0, 1.0);
	VERTEX.x += sin(TIME * 1.4 + phase) * amount * bend * bend;
}
"""
const NIGHT_TINT := Color("#5a6894")
## The festival's dark is softer and bluer: it has many more lights (style.md).
const NIGHT_TINTS: Dictionary = {"festival_night": Color("#6a6aa0")}
const LANTERN_COLOR := Color("#ffcf7a")
const LIGHT_ENERGY: float = 1.3
const LIGHT_SCALE: float = 1.6
## A map with many lights close together is lit less by each.
const LIGHT_ENERGY_DENSE: float = 0.9
const DENSE_LIGHTS: int = 16
const WALL_STEP: float = 150.0
const ICE_STEP: float = 95.0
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
var _dark: CanvasModulate
var _flying: int = -1
var _sway: ShaderMaterial
var _night_tint: Color = NIGHT_TINT
## Where glowing props shine from, in map pixels (lit on a night map).
var _light_spots: Array[Vector2] = []


func build(map: Dictionary) -> void:
	night = bool(map.get("night", false))
	var id: String = str(map.get("id", ""))
	_night_tint = NIGHT_TINTS.get(id, NIGHT_TINT)
	for raw: Variant in map["paths"]:
		var pts := PackedVector2Array()
		for p: Variant in raw:
			pts.append(Vector2(float(p[0]), float(p[1])))
		_paths.append(pts)
	for pad: Variant in map["pads"]:
		_pads.append(Vector2(float(pad["x"]), float(pad["y"])))
	var s: Array = map.get("shrine", [SIZE.x - 60, SIZE.y / 2])
	shrine_position = Vector2(float(s[0]), float(s[1]))
	var flying: Variant = map.get("flying_path")
	_flying = int(flying) if flying != null else -1
	_sway = ShaderMaterial.new()
	var shader := Shader.new()
	shader.code = SWAY_SHADER
	_sway.shader = shader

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
	for i: int in _paths.size():
		if i != _flying:
			drawn.append(_from_off_screen(_paths[i]))
	for pts: PackedVector2Array in drawn:
		var edge := Line2D.new()
		edge.points = pts
		edge.width = PATH_WIDTH + 16.0
		edge.default_color = Color(UiTheme.INK, 0.5 if night else 0.28)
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

	for patch: Variant in map.get("ice", []):
		_ice(patch as Dictionary)
	if _flying >= 0 and _flying < _paths.size():
		_flying_route(_paths[_flying])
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
	_stalls(map)
	_walls(map)
	_scatter(id)
	_shrine(map)
	if night:
		_night()


func flying_path() -> int:
	return _flying


## The route flyers take: dashes in the air, their shadow on the ground, and arrowheads.
func _flying_route(pts: PackedVector2Array) -> void:
	var dashes := PackedVector2Array()
	var carry: float = 0.0
	for i: int in range(1, pts.size()):
		var a: Vector2 = pts[i - 1]
		var b: Vector2 = pts[i]
		var length: float = a.distance_to(b)
		var dir: Vector2 = (b - a) / maxf(length, 0.001)
		var d: float = carry
		while d < length:
			dashes.append(a + dir * d)
			dashes.append(a + dir * minf(length, d + FLY_DASH))
			d += FLY_DASH + FLY_GAP
		carry = d - length
	add_child(_dashes(dashes, Vector2(10, 14), Color(UiTheme.INK, 0.2), 10.0))
	add_child(_dashes(dashes, Vector2(0, -FLY_LIFT), Color(UiTheme.WASHI, 0.8), 9.0))
	var flight: Texture2D = Assets.texture(&"map.prop.flight")
	for i: int in range(1, pts.size()):
		var mark := Sprite2D.new()
		mark.texture = flight
		mark.position = pts[i - 1].lerp(pts[i], 0.5) + Vector2(0, -FLY_LIFT)
		mark.rotation = (pts[i] - pts[i - 1]).angle()
		mark.scale = Vector2(0.6, 0.6)
		add_child(mark)


## Pairs of points as separate dashes, one Line2D each (drawn once, at build).
static func _dashes(pairs: PackedVector2Array, shift: Vector2, color: Color, width: float) -> Node2D:
	var holder := Node2D.new()
	for i: int in range(0, pairs.size() - 1, 2):
		var l := Line2D.new()
		l.points = PackedVector2Array([pairs[i] + shift, pairs[i + 1] + shift])
		l.width = width
		l.default_color = color
		l.begin_cap_mode = Line2D.LINE_CAP_ROUND
		l.end_cap_mode = Line2D.LINE_CAP_ROUND
		holder.add_child(l)
	return holder


## An ice patch: a stretch of a path ({path, from, to} in path distance) glazed with ice.
func _ice(patch: Dictionary) -> void:
	var index: int = int(patch.get("path", 0))
	if index < 0 or index >= _paths.size():
		return
	var tex: Texture2D = Assets.texture(&"map.prop.ice")
	var d: float = float(patch["from"])
	while d <= float(patch["to"]):
		var spr := Sprite2D.new()
		spr.texture = tex
		spr.position = point_at(index, d)
		spr.scale = Vector2.ONE * (PATH_WIDTH * 1.1 / tex.get_width())
		spr.rotation = (point_at(index, d + 1.0) - spr.position).angle()
		add_child(spr)
		d += ICE_STEP


## The point `distance` pixels along a path from its start.
func point_at(index: int, distance: float) -> Vector2:
	var pts: PackedVector2Array = _paths[index]
	var left: float = distance
	for i: int in range(1, pts.size()):
		var leg: float = pts[i - 1].distance_to(pts[i])
		if left <= leg:
			return pts[i - 1].lerp(pts[i], left / maxf(leg, 0.001))
		left -= leg
	return pts[pts.size() - 1]


## The festival's food stalls, where the map puts them.
func _stalls(map: Dictionary) -> void:
	for at: Variant in map.get("stalls", []):
		_sprite(&"map.prop.stall", Vector2(float(at[0]), float(at[1])), 0.5)


## Rashomon's broken walls: wall pieces along each segment, with gaps where a path or pad is.
func _walls(map: Dictionary) -> void:
	for seg: Variant in map.get("walls", []):
		var a := Vector2(float(seg[0][0]), float(seg[0][1]))
		var b := Vector2(float(seg[1][0]), float(seg[1][1]))
		var n: int = maxi(1, floori(a.distance_to(b) / WALL_STEP))
		for k: int in n + 1:
			var at: Vector2 = a.lerp(b, float(k) / n)
			if path_distance(at) < PATH_WIDTH * 0.9 or _near(at, _pads, 110.0):
				continue
			_sprite(&"map.prop.wall", at, 0.5)


## Moves a layer (the fireworks' sky) between the ground and the towers and yokai.
func put_under_entities(layer: Node2D) -> void:
	layer.reparent(self, false)
	move_child(layer, entities.get_index())


## Fireworks light the night: 0 is the plain night tint, 1 nearly day.
func lighten(k: float) -> void:
	if _dark != null:
		_dark.color = _night_tint.lerp(Color(1.0, 0.95, 0.9), clampf(k, 0.0, 1.0) * 0.3)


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
			var prop: StringName = StringName(spec[0])
			if SWAY_LOOPS.has(str(prop)):
				_swaying(prop, at, sc, rng)
				continue
			var spr := _sprite(prop, at, sc, rng.randf() < 0.5)
			if SWAYING.has(str(prop)):
				spr.material = _sway


func _shrine(map: Dictionary) -> void:
	var main_path: PackedVector2Array = _paths[0]
	var n: int = main_path.size()
	var dir: Vector2 = (main_path[n - 1] - main_path[n - 2]).normalized()
	# Rashomon's gate is twice a torii's width: it stands further down the path, so it does not
	# cover the shrine.
	var rashomon: bool = str(map.get("id", "")) == "rashomon"
	var gate_at: Vector2 = shrine_position - dir * (280.0 if rashomon else 170.0)
	_sprite(&"map.prop.gate_rashomon" if rashomon else &"map.prop.torii", gate_at + Vector2(0, 40), 0.45 if rashomon else 0.5)
	var base: Vector2 = shrine_position + Vector2(-20, -10)
	if base.x > SIZE.x - 90.0:
		base.x = SIZE.x - 90.0
	_sprite(&"shrine.base", base, 0.48)
	for lantern: Variant in map.get("lanterns", []):
		var at := Vector2(float(lantern[0]), float(lantern[1]))
		_sprite(&"map.prop.lantern", at + Vector2(-70, -60), 0.55)


## Dark, with each glowing prop (its manifest lights) and the shrine a light and an additive,
## unshaded glow over it.
func _night() -> void:
	_dark = CanvasModulate.new()
	_dark.color = _night_tint
	add_child(_dark)
	var point: Texture2D = Assets.texture(&"light.point")
	var glow: Texture2D = Assets.texture(&"light.lantern")
	var additive := CanvasItemMaterial.new()
	additive.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	additive.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	var spots: Array[Vector2] = _light_spots.duplicate()
	spots.append(shrine_position + Vector2(-20, -90))
	var energy: float = LIGHT_ENERGY_DENSE if spots.size() > DENSE_LIGHTS else LIGHT_ENERGY
	for at: Vector2 in spots:
		var light := PointLight2D.new()
		light.texture = point
		light.color = LANTERN_COLOR
		light.energy = energy
		light.texture_scale = LIGHT_SCALE
		light.position = at
		add_child(light)
		var halo := Sprite2D.new()
		halo.texture = glow
		halo.material = additive
		halo.position = at
		halo.scale = Vector2(0.5, 0.5)
		add_child(halo)


func _process(delta: float) -> void:
	if _fog == null:
		return
	_fog_x = fmod(_fog_x + FOG_SPEED * delta, FOG_WRAP)
	_fog.position.x = -BLEED - _fog_x


func _sprite(id: StringName, ground: Vector2, sc: float, flip: bool = false) -> Sprite2D:
	var spr := Sprite2D.new()
	spr.texture = Assets.texture(id)
	spr.centered = false
	spr.offset = -Assets.anchor(id)
	spr.position = ground
	spr.scale = Vector2(sc, sc)
	if flip:
		spr.flip_h = true
		spr.offset.x = Assets.anchor(id).x - spr.texture.get_width()
	entities.add_child(spr)
	_glows(id, ground, sc, flip)
	return spr


## A plant on its sway loop, each starting at its own frame.
func _swaying(id: StringName, ground: Vector2, sc: float, rng: RandomNumberGenerator) -> AnimatedSprite2D:
	var loop := StringName(String(id) + ".sway")
	var spr := AnimatedSprite2D.new()
	spr.sprite_frames = Assets.frames(loop)
	spr.centered = false
	spr.offset = -Assets.anchor(loop)
	spr.position = ground
	spr.scale = Vector2(sc, sc)
	spr.play(&"default")
	spr.frame = rng.randi() % spr.sprite_frames.get_frame_count(&"default")
	spr.speed_scale = rng.randf_range(0.8, 1.2)
	entities.add_child(spr)
	return spr


## Remembers where a glowing prop's lights are (manifest "lights"), for the night.
func _glows(id: StringName, ground: Vector2, sc: float, flip: bool) -> void:
	var anchor: Vector2 = Assets.anchor(id)
	for p: Vector2 in Assets.lights(id):
		var rel: Vector2 = p - anchor
		if flip:
			rel.x = -rel.x
		_light_spots.append(ground + rel * sc)


## Where the night's lights shine from, in map pixels.
func light_spots() -> Array[Vector2]:
	return _light_spots


static func _near(at: Vector2, points: Array[Vector2], radius: float) -> bool:
	for p: Vector2 in points:
		if p.distance_to(at) < radius:
			return true
	return false
