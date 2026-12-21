extends SceneTree

const Workout := preload("res://workout.gd")
var workout := Workout.new()
var failures := 0

func check(condition: bool, message: String) -> void:
	if not condition:
		failures += 1
		printerr(message)

func _initialize() -> void:
	for mode in ["training", "freeride"]:
		check(Workout.plans(mode).size() == (4 if mode == "training" else 3), "Plan count " + mode)
	for plan in 3:
		workout.configure("training", 200, plan, 100, 0)
		var elapsed := 0
		for block in Workout.intervals(plan):
			var status := workout.info(elapsed, 0)
			check(status.target_w == 2 * block[1] and status.percent == block[1], "Preset power")
			check(status.remaining == block[0] and status.progress == 0.0, "Preset timer")
			elapsed += block[0]
		check(workout.duration == elapsed and workout.info(elapsed, 0).target_w == 0, "Preset end")
	workout.configure("training", 250, 3, 80, 10, [[10, 100], [20, 50]])
	var custom := workout.info(2.5, 0)
	check(custom.progress == 0.25 and custom.remaining == 8 and custom.target_w == 200, "Custom timing and intensity")
	check(workout.duration == 30 and workout.info(10, 0).target_w == 100, "Custom transition")
	workout.configure("gpx", 200, 0, 120, 0)
	check(workout.duration == 0 and workout.info(5, 0.06).percent == 114, "Grade scaling")
	check(workout.info(5, -1).percent == 36 and workout.info(5, 1).percent == 144, "Grade limits")
	for plan in 3:
		workout.configure("freeride", 200, plan, 100, 123)
		var sequence := []
		for second in range(0, 180, 3):
			var status := workout.info(second, 0)
			check(workout.duration == 0 and status.percent >= 45 and status.percent <= 115, "Freeride bounds")
			if plan == 2:
				check((status.percent >= 95) == (second % 90 < 30), "Surge timing")
			if plan == 0 and not sequence.is_empty():
				check(absi(status.percent - sequence.back()) <= 5, "Smooth hills")
			sequence.append(status.percent)
		workout.configure("freeride", 200, plan, 100, 123)
		for i in range(sequence.size() - 1, -1, -1):
			check(workout.info(i * 3, 0).percent == sequence[i], "Deterministic seeking")
	workout.configure("ftp_test", 200, 0, 100, 0)
	check(workout.duration == 1500 and workout.info(299, 0).remaining == 1, "FTP warm-up end")
	check(workout.info(300, 0).remaining == 1200 and workout.info(1500, 0).remaining == 0, "FTP effort timer")
	for second in range(1, 1500):
		check(workout.info(second, 0).target_w == 0, "Self-paced target")
		workout.record_second(second, 400 if second <= 300 else (200 if second % 2 else 0))
	workout.record_second(1499, 200)
	workout.record_second(1501, 1000)
	check(workout.estimated_ftp() == 0, "Missing final second")
	workout.record_second(1500, 0)
	check(workout.estimated_ftp() == 95, "Full effort including coasting")
	workout.configure("ftp_test", 200, 0, 100, 0)
	check(workout.estimated_ftp() == 0, "Reset effort")
	print("Workout offline checks ", "passed" if failures == 0 else "failed")
	quit(1 if failures else 0)
