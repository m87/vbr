extends SceneTree

class Radio extends "res://bluetooth.gd":
	var commands := []
	func send(command: Dictionary):
		commands.append(command)
		if command.cmd in ["target","release"]:
			accept({"type":"control","role":"trainer","seq":trainer.seq,
				"state":"active" if command.cmd=="target" else "released",
				"watts":command.get("watts",0),"message":"OK"},Time.get_ticks_msec())

	func power(watts: int):
		accept({"type":"sample","source":"FTMS","role":"trainer","seq":trainer.seq,
			"power_w":watts,"cadence_rpm":80},Time.get_ticks_msec())

var failures := 0
var app
var radio := Radio.new()
var folder := ""

func check(ok: bool, label: String):
	if not ok:
		push_error(label)
		failures += 1

func snap(name: String):
	await process_frame
	if folder and DisplayServer.get_name()!="headless":
		await process_frame
		await RenderingServer.frame_post_draw
		check(root.get_texture().get_image().save_png(folder.path_join(name+".png"))==OK,name)

func _initialize():
	run.call_deferred()

func check_limits():
	var control := preload("res://resistance.gd").new()
	control.capabilities({"erg":true,"min_w":0,"max_w":4000,"step_w":1})
	var pedaling := {"power_w":140,"cadence_rpm":75}
	check(control.update(1,0,pedaling,200,75).is_empty(),"No automatic activation")
	control.arm()
	check(control.update(1,0,{"power_w":0},200,75).is_empty(),"No load at rest")
	check(control.update(1,100,pedaling,200,75).watts==60,"Controlled start from rest")
	check(control.update(1,999,pedaling,200,75).is_empty(),"Throttle")
	check(control.update(1,1100,pedaling,200,75).watts==70,"Gradual rise")
	check(control.update(1,2100,pedaling,200,75).watts==75,"Respect rider limit")
	check(control.update(1,3100,pedaling,50,75).watts==50,"Reduce power without ramp")
	for slow in [{"power_w":0},{"power_w":140,"cadence_rpm":30}]:
		check(control.update(1,3200,slow,200,75).is_empty(),"Brief coasting")
		check(control.update(1,4700,slow,200,75).cmd=="release" and not control.enabled,"Release on prolonged coasting or low cadence")
		check(control.reset_status()!="","Show pending reset")
		control.feedback({"state":"released"})
		check(control.reset_status()=="","Confirmed reset")
		control.arm()
		check(control.update(1,3100,pedaling,200,75).activate,"Reactivation")
	check(control.update(1,7700,pedaling,200,75).cmd=="release","Release on application delay")
	control.connection_lost()
	check(not control.available and not control.enabled and control.reset_status()!="","Warn if disconnected before reset")
	control.capabilities({"erg":true,"min_w":0,"max_w":4000,"step_w":1})
	check(control.update(2,8800,pedaling,200,75).is_empty(),"Reconnection stays manual")
	control.arm()
	check(control.update(2,8900,pedaling,200,75).activate,"New activation after reconnect")
	check(control.update(2,9000,{},200,75).cmd=="release","No power telemetry")

func check_gpx_targets():
	var path := "user://grade-check.gpx"
	var file := FileAccess.open(path,FileAccess.WRITE)
	file.store_string("""<gpx><trk><trkseg>
	<trkpt lat="0" lon="0"><ele>100</ele></trkpt>
	<trkpt lat="0" lon="0.001"><ele>100</ele></trkpt>
	<trkpt lat="0" lon="0.002"><ele>106.672</ele></trkpt>
	<trkpt lat="0" lon="0.003"><ele>100</ele></trkpt>
	</trkseg></trk></gpx>""")
	file.close()
	app.import_gpx(path)
	DirAccess.remove_absolute(ProjectSettings.globalize_path(path))
	check(app.mode=="gpx" and app.route.imported,"Import a grade profile")
	app.apply_ftp(200)
	app.act("control")
	app.act("start")
	for point in [[55,130],[167,190],[278,70]]:
		app.ride.distance = point[0]
		check(app.goal().target_w==point[1],"Imported grade to power")
		for i in 12:
			radio.resistance.last_send -= 1000
			app.advance(0)
		check(radio.commands.back().watts==point[1] and radio.resistance.confirmed==point[1],"Imported grade to trainer command")
	app.advance(60)
	check(app.page=="summary" and radio.commands.back().cmd=="release","GPX finish releases control")
	app.act("choose")
	app.act("builtin")
	app.apply_ftp(240)

func run():
	check_limits()
	if OS.get_cmdline_user_args().size():
		folder = OS.get_cmdline_user_args()[0]
		DirAccess.make_dir_recursive_absolute(folder)
	app = load("res://main.tscn").instantiate()
	app.automatic = false
	root.add_child(app)
	app.view = 0
	app.intensity = 100
	app.ceiling = 250
	app.ftp_set = false
	app.act("ftp")
	await snap("ftp")
	for digit in [2,4,0]:
		var key := InputEventKey.new()
		key.unicode = 48+digit
		key.pressed = true
		app._input(key)
	app.act("save_ftp")
	check(app.ftp_set and app.ftp==240,"Manual FTP input")
	app.act("demo")
	app.act("mode:freeride")
	app.act("plan:2")
	app.freeride_length = 0
	app.act("length_less")
	await snap("freeride")
	app.act("start")
	app.advance(1200)
	check(app.page=="ride" and app.ride.distance>4000,"Unlimited Freeride")
	app.act("finish")
	app.act("choose")
	app.act("length_more")
	app.act("length_more")
	app.act("start")
	app.advance(1000)
	check(app.page=="summary" and app.ride.active==900,"15-minute Freeride")
	app.act("choose")
	app.act("length_less")
	app.act("mode:training")
	await snap("training")
	app.act("edit")
	var count: int = app.custom.size()
	app.act("block_add")
	app.act("level_more")
	app.act("time_more")
	check(app.custom.size()==count+1 and app.custom[1][1]==app.custom[0][1]+5,"Custom block editing")
	await snap("editor")
	app.act("block_remove")
	app.act("back")
	app.act("plan:0")
	app.act("start")
	app.advance(301.0)
	check(app.goal().target_w==192 and app.sample.power_w==192,"Automated demo follows the second interval")
	await snap("interval_ride")
	app.advance(1500)
	check(app.page=="summary" and app.ride.active==1560 and app.ride.distance>4000,"Workout spans multiple laps")
	app.act("choose")
	app.act("mode:gpx")
	await snap("gpx_mode")
	app.act("ftp_test")
	await snap("test")
	app.act("start")
	app.advance(301)
	app.act("pause")
	app.act("pause")
	app.advance(1200)
	app.act("use_test")
	check(app.estimate()==0 and app.ftp==240,"Interrupted demo FTP cannot change settings")
	app.act("back")
	app.demo = false
	app.sensors = radio
	radio.trainer.reset("trainer")
	radio.trainer.state = "Connected"
	radio.power(210)
	radio.accept({"type":"capabilities","role":"trainer","seq":radio.trainer.seq-1,"erg":true,"min_w":0,"max_w":4000,"step_w":1},0)
	check(not radio.resistance.available,"Ignore old connection")
	radio.accept({"type":"capabilities","role":"trainer","seq":radio.trainer.seq,"erg":true,"min_w":0,"max_w":4000,"step_w":1},0)
	app.act("choose")
	app.act("mode:gpx")
	app.act("control")
	await snap("erg_setup")
	check(radio.resistance.enabled and radio.commands.is_empty(),"No commands before starting")
	app.act("start")
	app.advance(1)
	check(radio.commands.size()==1 and radio.commands[0].activate and radio.commands[0].watts==60,"Controlled start")
	radio.resistance.last_send -= 1000
	app.advance(1)
	check(radio.commands.back().watts==70 and not radio.commands.back().has("activate"),"Gradual increase")
	app.act("pause")
	check(radio.commands.back().cmd=="release" and not radio.resistance.confirmed,"Pause releases")
	app.act("pause")
	app.advance(1)
	check(radio.commands.back().get("activate",false),"Explicit resume")
	app.act("disarm")
	check(not radio.resistance.enabled and radio.commands.back().cmd=="release","Stop control")
	app.act("finish")
	app.act("choose")
	check_gpx_targets()
	app.act("control")
	app.act("ftp_test")
	var before: int = radio.commands.size()
	radio.power(100)
	app.act("start")
	app.advance(300)
	radio.power(250)
	app.sample = radio.readings()
	app.advance(601)
	await snap("effort")
	app.advance(600)
	check(app.page=="summary" and app.ride.active==1500 and app.estimate()==238,"95 percent of measured effort")
	check(before==radio.commands.size() and app.ftp==240,"Self-paced, no automatic FTP overwrite")
	await snap("test_result")
	app.act("use_test")
	check(app.ftp==238 and app.test_saved,"Explicit FTP confirmation")
	app.ftp = 10
	app.load_settings()
	check(app.ftp==238,"Persistent FTP")
	app.act("choose")
	app.act("mode:training")
	app.act("control")
	app.act("start")
	app.advance(1)
	radio.accept({"type":"control","role":"trainer","seq":radio.trainer.seq,"state":"error","message":"Rejected","reconnect":true},0)
	check(not radio.resistance.enabled and not radio.resistance.available and radio.readings().power_w==250,"Control failure preserves readings")
	check(radio.resistance.reset_status()!="","Unconfirmed control warning")
	app.act("finish")
	app.act("back")
	print("Ride modes and control checks, failures ",failures)
	quit(failures)
