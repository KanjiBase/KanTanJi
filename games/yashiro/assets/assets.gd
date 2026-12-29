extends Node
## Autoload `Assets`: every picture, sound, font, shader and particle scene by id, through
## assets/manifest.json. A missing id gives a visible placeholder (magenta box, beep) and logs
## once, so scenes can be built before their art exists.
##
## font() and shader() take the name inside their namespace, as in Assets.font(&"ui") for the id
## "font.ui"; every other getter takes the full id.

const MANIFEST := "res://assets/manifest.json"
const ROOT := "res://assets/"
const PLACEHOLDER_COLOR := Color(1.0, 0.0, 1.0)
## Which face fills the gaps of another: the brush face has only common kanji, and the Japanese
## UI face has no Latin Extended-A, which Czech needs.
const FONT_FALLBACK := {&"font.brush": &"font.ui", &"font.ui": &"font.latin"}

## ids asked for that the manifest lacks or whose file failed to load, each logged once
var missing: Dictionary = {}

var _entries: Dictionary = {}
var _cache: Dictionary = {}
var _placeholder_texture: Texture2D


func _init() -> void:
	var text := FileAccess.get_file_as_string(MANIFEST)
	var doc: Variant = JSON.parse_string(text)
	if doc is Dictionary and (doc as Dictionary).get("assets") is Dictionary:
		_entries = doc["assets"]
	else:
		push_error("Assets: cannot read %s" % MANIFEST)


func has(id: StringName) -> bool:
	return _entries.has(String(id))


func ids() -> PackedStringArray:
	return PackedStringArray(_entries.keys())


func entry(id: StringName) -> Dictionary:
	return _entries.get(String(id), {})


## Resource paths an entry uses (a frames entry has several).
func paths(id: StringName) -> PackedStringArray:
	var e := entry(id)
	var out := PackedStringArray()
	if e.has("path"):
		out.append(ROOT + String(e["path"]))
	for p: Variant in e.get("frames", []):
		out.append(ROOT + String(p))
	return out


## The point of the sprite that stands on the ground (or its centre), in texture pixels.
## Place a Sprite2D with centered = false and offset = -anchor.
func anchor(id: StringName) -> Vector2:
	var a: Array = entry(id).get("anchor", [])
	if a.size() == 2:
		return Vector2(a[0], a[1])
	return Vector2.ZERO


## Where a yokai's shield rings are centred, in texture pixels of its walk (the space of
## anchor()): the middle of its body. Vector2.ZERO when the id has no shield entry.
func shield_center(id: StringName) -> Vector2:
	var c: Array = entry(id).get("shield", [])
	if c.size() == 2:
		return Vector2(c[0], c[1])
	return Vector2.ZERO


## The outermost shield ring's radius in texture pixels, fitted to the yokai's silhouette; for
## the ring art itself (yokai.shield) the radius it is drawn at. Scale a ring by
## shield_radius(walk) / shield_radius(&"yokai.shield"). 0 when the id has none.
func shield_radius(id: StringName) -> float:
	return float(entry(id).get("shield_radius", 0.0))


## Light sources of a glowing prop (lanterns), in texture pixels, for a night board's lights.
func lights(id: StringName) -> PackedVector2Array:
	var out := PackedVector2Array()
	for p: Variant in entry(id).get("lights", []):
		var a: Array = p
		out.append(Vector2(a[0], a[1]))
	return out


## The boards of a shelf (shrine.shelf), each as its top surface: a Rect2 of zero height from
## the left end to the right end at the board's y, in texture pixels.
func shelves(id: StringName) -> Array[Rect2]:
	var out: Array[Rect2] = []
	for b: Variant in entry(id).get("shelves", []):
		var a: Array = b
		out.append(Rect2(a[0], a[2], float(a[1]) - float(a[0]), 0.0))
	return out


## Nine-patch margins [left, top, right, bottom] for a NinePatchRect, or [] when not a panel.
func patch(id: StringName) -> Array:
	return entry(id).get("patch", [])


func texture(id: StringName) -> Texture2D:
	var res := _load(id, "texture")
	if res is Texture2D:
		return res
	return _placeholder_tex()


## One picture for any id: a texture, or the first frame of an animation (for cards and shelves).
func still(id: StringName) -> Texture2D:
	if entry(id).get("type", "") == "frames":
		return frames(id).get_frame_texture(&"default", 0)
	return texture(id)


func frames(id: StringName) -> SpriteFrames:
	var key := String(id)
	if _cache.has(key):
		return _cache[key]
	var e := entry(id)
	var sf := SpriteFrames.new()
	sf.set_animation_speed(&"default", float(e.get("fps", 8)))
	sf.set_animation_loop(&"default", bool(e.get("loop", true)))
	if e.get("type", "") != "frames":
		_miss(id, "no frames entry")
		sf.add_frame(&"default", _placeholder_tex())
		return sf
	for p: Variant in e["frames"]:
		var tex := load(ROOT + String(p)) as Texture2D
		if tex == null:
			_miss(id, "cannot load %s" % p)
			tex = _placeholder_tex()
		sf.add_frame(&"default", tex)
	_cache[key] = sf
	return sf


func sound(id: StringName) -> AudioStream:
	var res := _load(id, "sound")
	if res is AudioStream:
		if entry(id).get("loop", false):
			_set_loop(res as AudioStream)
		return res
	return _beep()


func font(name: StringName) -> Font:
	var id := StringName("font." + String(name))
	var res := _load(id, "font")
	if res is FontFile:
		var f := res as FontFile
		var next: StringName = FONT_FALLBACK.get(id, &"")
		if f.fallbacks.is_empty() and next != &"" and has(next):
			f.fallbacks = [font(StringName(String(next).trim_prefix("font.")))]
		return f
	return ThemeDB.fallback_font


func shader(name: StringName) -> Shader:
	var id := StringName("shader." + String(name))
	var res := _load(id, "shader")
	if res is Shader:
		return res
	var s := Shader.new()
	s.code = "shader_type canvas_item;\nvoid fragment() { COLOR = vec4(1.0, 0.0, 1.0, texture(TEXTURE, UV).a); }\n"
	return s


## A ready particle effect (assets/fx/*.tscn). Instance it; it loops until freed, or emits once
## when its root's one_shot is set.
func scene(id: StringName) -> PackedScene:
	var res := _load(id, "scene")
	if res is PackedScene:
		return res
	var sprite := Sprite2D.new()
	sprite.texture = _placeholder_tex()
	var packed := PackedScene.new()
	packed.pack(sprite)
	sprite.free()
	return packed


func _load(id: StringName, type: String) -> Resource:
	var key := String(id)
	if _cache.has(key):
		return _cache[key]
	var e := entry(id)
	if e.is_empty():
		_miss(id, "not in the manifest")
		return null
	if e.get("type", "") != type:
		_miss(id, "is a %s, not a %s" % [e.get("type", "?"), type])
		return null
	var res := load(ROOT + String(e["path"]))
	if res == null:
		_miss(id, "cannot load %s" % e["path"])
		return null
	_cache[key] = res
	return res


func _miss(id: StringName, why: String) -> void:
	if missing.has(id):
		return
	missing[id] = why
	push_warning("Assets: %s %s; using a placeholder" % [id, why])


func _placeholder_tex() -> Texture2D:
	if _placeholder_texture == null:
		var img := Image.create(64, 64, false, Image.FORMAT_RGBA8)
		img.fill(PLACEHOLDER_COLOR)
		_placeholder_texture = ImageTexture.create_from_image(img)
	return _placeholder_texture


func _beep() -> AudioStreamWAV:
	var rate := 22050
	var n := int(rate * 0.15)
	var data := PackedByteArray()
	data.resize(n * 2)
	for i in n:
		var v := int(sin(TAU * 880.0 * i / rate) * 9000.0 * (1.0 - float(i) / n))
		data.encode_s16(i * 2, v)
	var wav := AudioStreamWAV.new()
	wav.format = AudioStreamWAV.FORMAT_16_BITS
	wav.mix_rate = rate
	wav.data = data
	return wav


func _set_loop(stream: AudioStream) -> void:
	if stream is AudioStreamOggVorbis:
		(stream as AudioStreamOggVorbis).loop = true
	elif stream is AudioStreamWAV:
		(stream as AudioStreamWAV).loop_mode = AudioStreamWAV.LOOP_FORWARD
