class_name BoardWeather extends Node2D
## What the sky does to the board: falling snow on the snowy temple and the blizzard that cuts
## tower range (`blizzard` events), and the festival's fireworks that light the night board for a
## moment (`fireworks` events). Pooled and preallocated: an event only restarts what is there.

const BURSTS: int = 4
const FIREWORK_COLORS: Array[Color] = [Color("#ffd36b"), Color("#ff7a8a"), Color("#8fd8ff"), Color("#c3ff8f")]
const BLIZZARD_FADE: float = 0.6
const SHELL_SECONDS: float = 1.1
const SHELL_RADIUS: float = 170.0
const SHELL_RAYS: int = 18
const GLOW_FADE: float = 1.6

## Called with 0..1 while fireworks light the board (the board brightens its night tint).
var lighten: Callable

var _snow: CPUParticles2D
var _veil: ColorRect
var _bursts: Array[Node2D] = []
var _burst_next: int = 0
var _rng := RandomNumberGenerator.new()
var _blizzard_left: float = 0.0
var _blizzard_total: float = 1.0
var _range_cut: float = 0.0
var _fireworks_left: float = 0.0
var _fireworks_total: float = 1.0
var _next_burst: float = 0.0
var _snowing: bool = false
## Each drawn burst: where, its colour and its age (seconds; < 0 when idle).
var _shell_at: PackedVector2Array = PackedVector2Array()
var _shell_color: PackedColorArray = PackedColorArray()
var _shell_t: PackedFloat32Array = PackedFloat32Array()
var _glow: float = 0.0


func setup(map_id: String) -> void:
	_rng.seed = hash(map_id)
	# The shells are light: added on top, and not dimmed by a night map's tint.
	var light := CanvasItemMaterial.new()
	light.blend_mode = CanvasItemMaterial.BLEND_MODE_ADD
	light.light_mode = CanvasItemMaterial.LIGHT_MODE_UNSHADED
	material = light
	_snowing = map_id == "snow_temple"
	_snow = CPUParticles2D.new()
	_snow.texture = _flake()
	_snow.amount = 140
	_snow.lifetime = 7.0
	_snow.preprocess = 7.0
	_snow.emission_shape = CPUParticles2D.EMISSION_SHAPE_RECTANGLE
	_snow.emission_rect_extents = Vector2(Board.SIZE.x * 0.7, 10)
	_snow.position = Vector2(Board.SIZE.x / 2.0, -60)
	_snow.direction = Vector2(0.15, 1)
	_snow.spread = 12.0
	_snow.gravity = Vector2(0, 30)
	_snow.initial_velocity_min = 50.0
	_snow.initial_velocity_max = 110.0
	_snow.scale_amount_min = 0.5
	_snow.scale_amount_max = 1.1
	_snow.color = Color(1, 1, 1, 0.85)
	_snow.emitting = _snowing
	_snow.visible = _snowing
	add_child(_snow)
	_veil = ColorRect.new()
	_veil.color = Color(0.92, 0.95, 1.0, 0.0)
	_veil.position = Vector2(-Board.BLEED, -Board.BLEED)
	_veil.size = Board.SIZE + Vector2(Board.BLEED, Board.BLEED) * 2.0
	_veil.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_veil.visible = false
	add_child(_veil)
	var packed: PackedScene = Assets.scene(&"particles.fireworks") if Assets.has(&"particles.fireworks") else Assets.scene(&"particles.gold")
	for i: int in BURSTS:
		var fx := packed.instantiate() as Node2D
		add_child(fx)
		BattleEffects._quiet(fx)
		fx.scale = Vector2(2.2, 2.2)
		_bursts.append(fx)
	_shell_at.resize(BURSTS)
	_shell_color.resize(BURSTS)
	_shell_t.resize(BURSTS)
	_shell_t.fill(-1.0)


## A soft white dot for a snowflake.
static func _flake() -> Texture2D:
	var g := Gradient.new()
	g.set_color(0, Color(1, 1, 1, 1))
	g.set_color(1, Color(1, 1, 1, 0))
	var t := GradientTexture2D.new()
	t.gradient = g
	t.fill = GradientTexture2D.FILL_RADIAL
	t.fill_from = Vector2(0.5, 0.5)
	t.fill_to = Vector2(1.0, 0.5)
	t.width = 24
	t.height = 24
	return t


## A blizzard for `seconds`: white veil, driving snow, tower range cut by `range_cut` (0..1).
func blizzard(seconds: float, range_cut: float) -> void:
	_blizzard_left = seconds
	_blizzard_total = maxf(seconds, 0.01)
	_range_cut = range_cut
	_veil.visible = true
	_snow.visible = true
	_snow.emitting = true
	_snow.direction = Vector2(1.0, 0.6)
	_snow.initial_velocity_min = 260.0
	_snow.initial_velocity_max = 420.0


## The share of range the blizzard takes now, 0 when none.
func range_cut() -> float:
	return _range_cut if _blizzard_left > 0.0 else 0.0


func fireworks(seconds: float) -> void:
	_fireworks_left = seconds
	_fireworks_total = maxf(seconds, 0.01)
	_next_burst = 0.0


func is_lit() -> bool:
	return _fireworks_left > 0.0


## How bright the last burst still lights the board, 0..1.
func glow() -> float:
	return _glow


func _process(delta: float) -> void:
	if _blizzard_left > 0.0:
		_blizzard_left = maxf(0.0, _blizzard_left - delta)
		var since: float = _blizzard_total - _blizzard_left
		var k: float = minf(1.0, minf(since, _blizzard_left) / BLIZZARD_FADE)
		_veil.color.a = 0.34 * k
		if _blizzard_left <= 0.0:
			_veil.visible = false
			_snow.direction = Vector2(0.15, 1)
			_snow.initial_velocity_min = 50.0
			_snow.initial_velocity_max = 110.0
			_snow.emitting = _snowing
			_snow.visible = _snowing
	if _fireworks_left > 0.0:
		_fireworks_left = maxf(0.0, _fireworks_left - delta)
		_next_burst -= delta
		if _next_burst <= 0.0:
			_next_burst = 0.35
			_burst()
	if _glow > 0.0:
		_glow = maxf(0.0, _glow - delta * GLOW_FADE)
		if lighten.is_valid():
			lighten.call(_glow)
	var drawing: bool = false
	for i: int in BURSTS:
		if _shell_t[i] >= 0.0:
			_shell_t[i] += delta
			if _shell_t[i] > SHELL_SECONDS:
				_shell_t[i] = -1.0
			drawing = true
	if drawing:
		queue_redraw()


## Each shell: rays of light flying out and fading, with a bright core at first.
func _draw() -> void:
	for i: int in BURSTS:
		var t: float = _shell_t[i]
		if t < 0.0:
			continue
		var k: float = t / SHELL_SECONDS
		var c: Color = _shell_color[i]
		c.a = 1.0 - k
		var r: float = SHELL_RADIUS * sqrt(k)
		for ray: int in SHELL_RAYS:
			var dir := Vector2.from_angle(TAU * ray / SHELL_RAYS)
			var droop := Vector2(0, 40.0 * k * k)
			draw_line(_shell_at[i] + dir * r * 0.7 + droop, _shell_at[i] + dir * r + droop, c, 5.0)
			draw_circle(_shell_at[i] + dir * r + droop, 4.0, Color(1, 1, 1, c.a))
		if k < 0.25:
			draw_circle(_shell_at[i], 30.0 * (1.0 - k * 4.0), Color(1, 1, 0.9, 0.9))


func _burst() -> void:
	var i: int = _burst_next
	var fx: Node2D = _bursts[i]
	_burst_next = (_burst_next + 1) % BURSTS
	fx.position = Vector2(_rng.randf_range(200.0, Board.SIZE.x - 200.0), _rng.randf_range(120.0, 420.0))
	fx.modulate = FIREWORK_COLORS[_rng.randi() % FIREWORK_COLORS.size()]
	_shell_at[i] = fx.position
	_shell_color[i] = fx.modulate
	_shell_t[i] = 0.0
	_glow = 1.0
	for child: Node in fx.get_children():
		if child is CPUParticles2D:
			(child as CPUParticles2D).restart()
