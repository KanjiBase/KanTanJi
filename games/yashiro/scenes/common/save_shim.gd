class_name SaveShim extends RefCounted
## SHIM: SaveGame has no public way to set a data key yet (only stars, maps and settings), and
## api/ is not this builder's to change. The integrator replaces SaveShim.set_value(key, value)
## with a SaveGame.set_value(key, value) that marks the save dirty and writes user://save.json
## at once, as record_stars does, and deletes this file.


static func set_value(key: String, value: Variant) -> void:
	SaveGame.data[key] = value
	SaveGame.call(&"_changed")
