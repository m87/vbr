extends SceneTree

var failures := 0

func check(condition: bool, message: String):
	if not condition:
		printerr(message)
		failures += 1

func _initialize():
	var output := OS.get_environment("VBR_FIT_TEST_DIR")
	if output.is_empty():
		output = OS.get_user_data_dir()
	var route = preload("res://route.gd").new()
	var ride = preload("res://ride.gd").new(route)
	var book = preload("res://logbook.gd").new()
	var sample := {"power_w":180,"power_source":"FTMS","cadence_rpm":80.5,
		"cadence_source":"FTMS","heart_rate_bpm":125,"heart_rate_source":"HR"}
	book.begin(route,85,sample)
	check(book.error == "",book.error)
	check(book.save_fit(output.path_join("partial.fit"),true) != "", "Export before finish")
	var capture := func(): book.record(ride,sample)
	ride.second.connect(capture)
	ride.advance(1.0,sample)
	sample.erase("heart_rate_bpm")
	sample.power_w = 0
	ride.advance(1.25,sample)
	book.event("pause",ride,sample)
	OS.delay_msec(1100)
	book.record(ride,sample)
	book.event("resume",ride,sample)
	sample.power_w = 210
	ride.advance(1.25,sample)
	book.event("pause",ride,{})
	OS.delay_msec(100)
	book.event("finish",ride,sample)
	check(book.elapsed() >= 4.69 and book.elapsed() < 7, "Elapsed time")
	for option in [true,false]:
		var status: String = book.save_fit(output.path_join("hr.fit" if option else "private.fit"),option)
		check(status.is_empty(),status)
	var ongoing = preload("res://logbook.gd").new()
	sample.heart_rate_bpm = 257
	ongoing.begin(route,85,sample)
	sample.heart_rate_bpm = 254
	ongoing.event("finish",ride,sample)
	check(ongoing.save_fit(output.path_join("fraction.fit"),true).is_empty(),"Final sample and heart rate range")
	print(JSON.stringify({"distance":ride.distance,"active":ride.active,"elapsed":book.elapsed()}))
	ride.second.disconnect(capture)
	quit(failures)
