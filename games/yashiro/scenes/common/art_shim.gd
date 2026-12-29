class_name ArtShim extends RefCounted
## SHIM until the art of the first play test lands (ARCHITECTURE.md "Additions after the first play
## test", new asset ids): an id the manifest does not have yet is drawn with an existing one
## instead of the magenta placeholder. The integrator replaces ArtShim.texture(id) with
## Assets.texture(id) and deletes this file.

const STAND_INS: Dictionary = {
	&"shrine.shelf": &"ui.panel.dark",
	&"ui.card.info": &"ui.panel",
	&"ui.damage.physical": &"projectile.arrow",
	&"ui.damage.spirit": &"projectile.talisman",
	&"ui.damage.area": &"fx.lightning",
	&"ui.focus.on": &"ui.icon.combo",
	&"ui.threat": &"fx.fire",
	&"ui.button.start_wave": &"ui.button",
	&"charm.suzu": &"projectile.bell",
	&"charm.kaeshi_fuda": &"charm.ofuda",
	&"charm.kitsune_men": &"yokai.kitsune.walk",
	&"map.festival_night.ground": &"map.castle_town.ground",
	&"map.snow_temple.ground": &"map.mountain_pass.ground",
	&"map.rashomon.ground": &"map.castle_town.ground",
	&"yokai.yurei.walk": &"yokai.hitodama.walk",
	&"yokai.rokurokubi.walk": &"yokai.nopperabo.walk",
	&"yokai.karakasa.walk": &"yokai.tengu.walk",
	&"yokai.nurikabe.walk": &"yokai.kappa.walk",
	&"yokai.jorogumo.walk": &"yokai.tsuchigumo.walk",
	&"yokai.kumo.walk": &"yokai.tsuchigumo.walk",
}


static func has(id: StringName) -> bool:
	return Assets.has(id) or STAND_INS.has(id)


## The id to draw: `id` itself once the manifest has it.
static func resolve(id: StringName) -> StringName:
	return id if Assets.has(id) or not STAND_INS.has(id) else STAND_INS[id]


static func texture(id: StringName) -> Texture2D:
	var use: StringName = resolve(id)
	if Assets.entry(use).get("type", "") == "frames":
		return Assets.frames(use).get_frame_texture(&"default", 0)
	return Assets.texture(use)
