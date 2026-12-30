extends SceneTree
## Plays whole runs with bot policies and prints how they went.
##   godot --headless --path games/yashiro -s sim/balance.gd -- [--map=bamboo_grove] [--policy=perfect]
##        [--seeds=5] [--size=30] [--full] [--summary]
## Without --map or --policy it plays every map with every policy. --full gives the bot everything
## the shop sells; --summary prints one line per map and policy.

func _initialize() -> void:
	var args: Dictionary = {}
	for a: String in OS.get_cmdline_user_args():
		var kv: PackedStringArray = a.trim_prefix("--").split("=", true, 1)
		args[kv[0]] = kv[1] if kv.size() > 1 else "true"
	# Autoloads are not in the tree yet while a -s script initialises, so load the content here.
	var content: Node = (load("res://game/content.gd") as GDScript).new()
	if not (content.get("errors") as PackedStringArray).is_empty():
		printerr("content has errors, see above")
		content.free()
		quit(1)
		return
	var map_ids: PackedStringArray = [str(args["map"])] if args.has("map") else content.call("map_ids")
	var policies: PackedStringArray = [str(args["policy"])] if args.has("policy") else PackedStringArray(Bot.POLICIES.keys())
	var seeds: int = int(args.get("seeds", "5"))
	var size: int = int(args.get("size", "30"))
	for map_id: String in map_ids:
		var map: Dictionary = content.call("map", map_id)
		for policy: String in policies:
			var wins: int = 0
			var stars: PackedStringArray = []
			var waves: PackedStringArray = []
			var seconds: float = 0.0
			var wall: float = 0.0
			var questions: int = 0
			var unasked: int = 0
			for s: int in range(1, seeds + 1):
				var loadout: Loadout = Loadout.full() if args.has("full") else Loadout.from_owned({})
				var run: Run = Run.create(map, Bot.sample_items(s, size), loadout, s)
				var report: Dictionary = Bot.new(policy, s, loadout).play(run)
				if str(report["result"]) == "won":
					wins += 1
				stars.append(str(report["stars"]))
				waves.append(str(report["wave"]))
				seconds += float(report["seconds"])
				wall += float(report["wall_seconds"])
				questions += int(report["questions"])
				unasked += int(report["without_question"])
				if not args.has("summary"):
					print("%-14s %-9s seed %-3d %-5s wave %d lives %2d stars %d  %5.1fs (%5.1fs felt)  q %3d right %3d unasked %2d  shields %3d  casts %2d  lost towers %d  spirit %s  leaks %s" % [
					map_id, policy, s, report["result"], report["wave"], report["lives"], report["stars"],
					report["seconds"], report["wall_seconds"], report["questions"], report["right"], report["without_question"], report["shields_broken"],
					report["abilities"], report["towers_lost"], str(report["spirit_curve"]), str(report["leaks"])])
					print("    tiers %s empty pads %d income %s" % [str(report["tiers"]), report["empty_pads"], str(report["income"])])
					print("    " + str(report["timeline"]))
			print("%-14s %-9s won %d/%d  stars %s  waves %s  avg %.0fs (%.0fs felt)  avg q %d  unasked %d" % [map_id, policy, wins, seeds,
				",".join(stars), ",".join(waves), seconds / seeds, wall / seeds, questions / seeds, unasked / seeds])
	content.free()
	quit(0)
