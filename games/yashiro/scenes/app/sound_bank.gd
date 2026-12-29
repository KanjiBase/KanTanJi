class_name SoundBank extends Node
## A few pooled players for effects and one for music, honouring the mute settings.

const VOICES: int = 6

var _players: Array[AudioStreamPlayer] = []
var _next: int = 0
var _music: AudioStreamPlayer
var _last_played: Dictionary = {}


func _ready() -> void:
	for i: int in VOICES:
		var p := AudioStreamPlayer.new()
		add_child(p)
		_players.append(p)
	_music = AudioStreamPlayer.new()
	_music.volume_db = -10.0
	add_child(_music)


## Plays an effect; the same id is not restarted within 50 ms, so a burst of hits stays one sound.
func play(id: StringName, volume_db: float = 0.0, pitch: float = 1.0) -> void:
	if not GameSettings.sfx_on() or _players.is_empty():
		return
	var now: int = Time.get_ticks_msec()
	if now - int(_last_played.get(id, -1000)) < 50:
		return
	_last_played[id] = now
	var p: AudioStreamPlayer = _players[_next]
	_next = (_next + 1) % _players.size()
	p.stream = Assets.sound(id)
	p.volume_db = volume_db
	p.pitch_scale = pitch
	p.play()


func music(id: StringName) -> void:
	if _music == null:
		return
	if not GameSettings.music_on():
		_music.stop()
		return
	var stream: AudioStream = Assets.sound(id)
	if _music.stream == stream and _music.playing:
		return
	_music.stream = stream
	_music.play()


func stop_music() -> void:
	if _music != null:
		_music.stop()
