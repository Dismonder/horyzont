extends SceneTree

# Temporary CI check: every audio file must load as a stream with the expected loop flag.
func _init() -> void:
	var failed := 0
	var total := 0
	for group in ["ambience", "effects", "interface", "music"]:
		var dir := "res://assets/audio/%s" % group
		for file in DirAccess.get_files_at(dir):
			if not (file.ends_with(".wav") or file.ends_with(".ogg")):
				continue
			total += 1
			var stream = load(dir + "/" + file)
			var name: String = file.get_basename()
			var want: bool = group == "ambience" or name.ends_with("_loop") or (group == "music" and not name.ends_with("_sting"))
			var looped := false
			if stream is AudioStreamOggVorbis:
				looped = stream.loop
			elif stream is AudioStreamWAV:
				looped = stream.loop_mode != AudioStreamWAV.LOOP_DISABLED
			var ok: bool = stream is AudioStream and stream.get_length() > 0.0 and looped == want
			if not ok:
				failed += 1
			print("%s %s/%s %.3fs loop=%s" % ["ok" if ok else "FAIL", group, file, stream.get_length() if stream else 0.0, looped])
	print("AUDIO CHECK done failed=%d total=%d" % [failed, total])
	quit(1 if failed > 0 or total == 0 else 0)
