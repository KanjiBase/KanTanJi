"""Ready particle scenes (assets/fx/*.tscn): CPUParticles2D only, safe on web and Compatibility."""

from __future__ import annotations

from ink import BAMBOO, FROST, GOLD, INK, SAKURA, VERMILION

WHITE = "#ffffff"
SOFT = ("smoke", "spark")  # Kenney PNGs; the rest are our SVGs

# name -> emitters: (texture, additive blend, CPUParticles2D settings, colour ramp [(offset, colour, alpha)])
SCENES = {
    "hit": [
        ("hit", True, dict(amount=5, lifetime=0.35, explosiveness=1.0, spread=180.0, velocity=(40, 120),
                           scale=(0.3, 0.55), scale_curve=(1.0, 0.2), angle=(0, 360)),
         [(0, WHITE, 1), (0.4, GOLD, 0.9), (1, GOLD, 0)]),
        ("spark", True, dict(amount=10, lifetime=0.4, explosiveness=1.0, spread=180.0, velocity=(140, 280),
                             damping=(200, 300), scale=(0.15, 0.3)),
         [(0, WHITE, 1), (0.5, VERMILION, 0.8), (1, VERMILION, 0)]),
    ],
    "shatter": [
        ("shatter", False, dict(amount=16, lifetime=0.8, explosiveness=1.0, spread=180.0, velocity=(140, 340),
                                gravity=(0, 700), angular=(-720, 720), angle=(0, 360), scale=(0.7, 1.2)),
         [(0, WHITE, 1), (0.6, FROST, 1), (1, FROST, 0)]),
        ("spark", True, dict(amount=8, lifetime=0.3, explosiveness=1.0, spread=180.0, velocity=(60, 160),
                             scale=(0.3, 0.6)),
         [(0, WHITE, 1), (1, FROST, 0)]),
    ],
    "ink": [
        ("smoke", False, dict(amount=5, lifetime=0.9, explosiveness=0.9, spread=180.0, velocity=(10, 40),
                              scale=(0.5, 0.9), scale_curve=(0.5, 1.2), angle=(0, 360)),
         [(0, INK, 0.7), (1, INK, 0)]),
        ("ink", False, dict(amount=9, lifetime=0.8, explosiveness=1.0, spread=180.0, velocity=(60, 200),
                            damping=(150, 250), scale=(0.15, 0.45), scale_curve=(0.4, 1.0), angle=(0, 360)),
         [(0, INK, 1), (0.7, INK, 0.9), (1, INK, 0)]),
    ],
    "lightning": [
        ("lightning", True, dict(amount=3, lifetime=0.22, explosiveness=0.5, spread=8.0, direction=(0, 1),
                                 velocity=(0, 10), emission_rect=(30, 6), scale=(0.8, 1.3)),
         [(0, WHITE, 1), (0.5, GOLD, 1), (1, GOLD, 0)]),
        ("spark", True, dict(amount=10, lifetime=0.35, explosiveness=0.8, spread=180.0, velocity=(80, 200),
                             offset=(0, 60), scale=(0.15, 0.35)),
         [(0, WHITE, 1), (1, FROST, 0)]),
    ],
    "frost": [
        ("frost", True, dict(amount=12, lifetime=1.3, spread=180.0, velocity=(8, 24), sphere=44.0,
                             gravity=(0, 18), angular=(-90, 90), angle=(0, 360), scale=(0.3, 0.7)),
         [(0, FROST, 0), (0.2, WHITE, 1), (1, FROST, 0)]),
    ],
    "fire": [
        ("fire", False, dict(amount=22, lifetime=0.7, spread=16.0, direction=(0, -1), velocity=(40, 80),
                             gravity=(0, -140), sphere=16.0, angle=(-15, 15), scale=(0.35, 0.65), scale_curve=(1.0, 0.1)),
         [(0, GOLD, 1), (0.35, VERMILION, 1), (0.8, VERMILION, 0.6), (1, INK, 0)]),
        ("spark", True, dict(amount=8, lifetime=0.8, spread=30.0, direction=(0, -1), velocity=(60, 120),
                             gravity=(0, -60), sphere=12.0, scale=(0.1, 0.2)),
         [(0, GOLD, 1), (1, VERMILION, 0)]),
    ],
    "stun": [
        ("stun", True, dict(amount=5, lifetime=1.0, spread=0.0, velocity=(0, 0), sphere_surface=26.0,
                            orbit=(0.9, 1.1), scale=(0.6, 0.85)),
         [(0, GOLD, 0), (0.2, GOLD, 1), (0.8, WHITE, 1), (1, GOLD, 0)]),
    ],
    "heal": [
        ("heal", False, dict(amount=12, lifetime=1.4, spread=180.0, velocity=(10, 30), sphere=40.0,
                             gravity=(0, -50), angular=(-120, 120), angle=(0, 360), scale=(0.6, 1.0)),
         [(0, SAKURA, 0), (0.2, SAKURA, 1), (1, WHITE, 0)]),
        ("spark", True, dict(amount=6, lifetime=1.0, spread=180.0, velocity=(5, 15), sphere=30.0,
                             gravity=(0, -40), scale=(0.2, 0.4)),
         [(0, GOLD, 0), (0.3, GOLD, 1), (1, GOLD, 0)]),
    ],
    "gold": [
        ("spark", True, dict(amount=10, lifetime=1.2, spread=180.0, velocity=(5, 20), sphere=36.0,
                             gravity=(0, -30), scale=(0.25, 0.5)),
         [(0, GOLD, 0), (0.3, GOLD, 1), (1, GOLD, 0)]),
    ],
}

# Fireworks: bursts in the palette's colours at different heights; with different lifetimes they
# go off one after another while looping, and all at once as a one-shot volley.
_BURSTS = [((-420, -260), VERMILION, 1.7), ((260, -340), GOLD, 2.1), ((-60, -140), SAKURA, 1.9),
           ((520, -120), FROST, 2.3), ((-640, -60), BAMBOO, 2.0), ((80, -420), GOLD, 2.5)]
SCENES["fireworks"] = []
for (_x, _y), _c, _life in _BURSTS:
    SCENES["fireworks"].append(
        ("firework", True, dict(amount=64, lifetime=_life, explosiveness=1.0, spread=180.0, velocity=(220, 400),
                                damping=(80, 130), gravity=(0, 70), offset=(_x, _y), scale=(0.9, 1.5),
                                scale_curve=(1.0, 0.25)),
         [(0, WHITE, 1), (0.25, _c, 1), (0.8, _c, 0.7), (1, _c, 0)]))
    SCENES["fireworks"].append(
        ("spark", True, dict(amount=8, lifetime=_life, explosiveness=1.0, spread=180.0, velocity=(0, 30),
                             offset=(_x, _y), scale=(2.5, 4.0)),
         [(0, WHITE, 1), (0.12, _c, 0.6), (0.3, _c, 0), (1, _c, 0)]))  # a flash in step with its burst
# Weather: a band 2600 px wide falling about 1100 px from the root, already full when shown.
SCENES["snow"] = [
    ("snow", True, dict(amount=240, lifetime=11.0, preprocess=11.0, spread=12.0, direction=(0.1, 1),
                        velocity=(60, 120), gravity=(8, 4), emission_rect=(1300, 10), angular=(-40, 40),
                        scale=(0.35, 0.9)),
     [(0, WHITE, 0), (0.08, WHITE, 0.95), (0.85, WHITE, 0.9), (1, WHITE, 0)]),
]
SCENES["rain"] = [
    ("rain", True, dict(amount=300, lifetime=1.0, preprocess=1.0, spread=2.0, direction=(-0.22, 1),
                        velocity=(1000, 1250), emission_rect=(1400, 10), offset=(120, 0), align=True,
                        scale=(0.6, 1.1)),
     [(0, FROST, 0), (0.1, WHITE, 0.55), (0.9, FROST, 0.45), (1, FROST, 0)]),
]

GLYPH_LABEL = """[node name="Glyph" type="Label" parent="."]
offset_left = -60.0
offset_top = -70.0
offset_right = 60.0
offset_bottom = 50.0
theme_override_colors/font_color = Color(0.133, 0.125, 0.114, 1)
theme_override_colors/font_outline_color = Color(0.953, 0.918, 0.847, 1)
theme_override_constants/outline_size = 14
theme_override_font_sizes/font_size = 88
text = "電"
horizontal_alignment = 1
vertical_alignment = 1"""


def _rgba(hexcol: str, a: float) -> str:
    h = hexcol.lstrip("#")
    return "%.3f, %.3f, %.3f, %.3f" % (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a)


def _emitter(i: int, tex: str, additive: bool, p: dict) -> list[str]:
    lines = [f'[node name="P{i}" type="CPUParticles2D" parent="."]']
    if additive:
        lines.append('material = SubResource("add")')
    if "offset" in p:
        lines.append(f"position = Vector2({p['offset'][0]}, {p['offset'][1]})")
    lines += [f"amount = {p['amount']}", f"lifetime = {p['lifetime']}",
              f"explosiveness = {p.get('explosiveness', 0.0)}", "randomness = 0.2",
              f'texture = ExtResource("tex_{tex}")']
    if "preprocess" in p:
        lines.append(f"preprocess = {p['preprocess']}")
    if p.get("align"):
        lines.append("particle_flag_align_y = true")
    if "sphere" in p:
        lines += ["emission_shape = 1", f"emission_sphere_radius = {p['sphere']}"]
    elif "sphere_surface" in p:
        lines += ["emission_shape = 2", f"emission_sphere_radius = {p['sphere_surface']}"]
    elif "emission_rect" in p:
        r = p["emission_rect"]
        lines += ["emission_shape = 3", f"emission_rect_extents = Vector2({r[0]}, {r[1]})"]
    d = p.get("direction", (1, 0))
    g = p.get("gravity", (0, 0))
    lines += [f"direction = Vector2({d[0]}, {d[1]})", f"spread = {p['spread']}", f"gravity = Vector2({g[0]}, {g[1]})",
              f"initial_velocity_min = {p['velocity'][0]}", f"initial_velocity_max = {p['velocity'][1]}"]
    for key, prop in (("angular", "angular_velocity"), ("angle", "angle"), ("orbit", "orbit_velocity"),
                      ("damping", "damping")):
        if key in p:
            lines += [f"{prop}_min = {p[key][0]}", f"{prop}_max = {p[key][1]}"]
    lines += [f"scale_amount_min = {p['scale'][0]}", f"scale_amount_max = {p['scale'][1]}"]
    if "scale_curve" in p:
        lines.append(f'scale_amount_curve = SubResource("curve{i}")')
    lines.append(f'color_ramp = SubResource("ramp{i}")')
    return lines


def scene_text(name: str, emitters: list) -> str:
    ext = ['[ext_resource type="Script" path="res://assets/fx/fx.gd" id="script"]']
    subs: list[str] = []
    root = [f'[node name="{name.capitalize()}" type="Node2D"]', 'script = ExtResource("script")']
    if name == "shatter":
        root.append('glyph = "電"')
    nodes = ["\n".join(root)]
    textures: set[str] = set()
    for i, (tex, additive, p, ramp) in enumerate(emitters):
        if tex not in textures:
            textures.add(tex)
            ext_name = "png" if tex in SOFT else "svg"
            ext.append(f'[ext_resource type="Texture2D" path="res://assets/fx/textures/{tex}.{ext_name}" id="tex_{tex}"]')
        offsets = ", ".join(f"{o:g}" for o, _, _ in ramp)
        colours = ", ".join(_rgba(c, a) for _, c, a in ramp)
        subs.append(f'[sub_resource type="Gradient" id="ramp{i}"]\noffsets = PackedFloat32Array({offsets})\n'
                    f"colors = PackedColorArray({colours})")
        if "scale_curve" in p:
            a, b = p["scale_curve"]
            subs.append(f'[sub_resource type="Curve" id="curve{i}"]\nmax_value = {max(a, b, 1.0):g}\n'
                        f"_data = [Vector2(0, {a:g}), 0.0, 0.0, 0, 0, Vector2(1, {b:g}), 0.0, 0.0, 0, 0]\n"
                        "point_count = 2")
        nodes.append("\n".join(_emitter(i, tex, additive, p)))
    if any(additive for _, additive, _, _ in emitters):
        subs.insert(0, '[sub_resource type="CanvasItemMaterial" id="add"]\nblend_mode = 1')
    if name == "shatter":
        nodes.append(GLYPH_LABEL)
    return (f"[gd_scene load_steps={len(ext) + len(subs) + 1} format=3]\n\n" + "\n".join(ext) + "\n\n"
            + "\n\n".join(subs) + "\n\n" + "\n\n".join(nodes) + "\n")


def build(out: str) -> dict:
    entries = {}
    for name, emitters in SCENES.items():
        rel = f"fx/{name}.tscn"
        with open(f"{out}/{rel}", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(scene_text(name, emitters))
        entries[f"particles.{name}"] = {"type": "scene", "path": rel}
    return entries
