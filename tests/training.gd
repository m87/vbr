extends "res://main.gd"

class SimulatedRadio extends "res://bluetooth.gd":
	func launch() -> bool:
		return true

	func send(command: Dictionary):
		if command.cmd=="connect":
			accept({"type":"state","role":command.role,"seq":command.seq,"state":"Connected"},Time.get_ticks_msec())

var failures := 0
var real := false
var garmin := false

func _ready():
	super()
	automatic = false
	real = OS.get_environment("VBR_TEST_DIRETO")=="1"
	garmin = OS.get_environment("VBR_TEST_GARMIN")=="1"
	run.call_deferred()

func check(ok: bool, message: String):
	if not ok:
		printerr(message)
		failures += 1

func check_ports(stage: String):
	if not real or OS.get_name()!="Linux":
		return
	var lines := []
	check(OS.execute("ss",["-lntup"],lines)==0,"Run ss")
	for pid in [OS.get_process_id(),sensors.child.get("pid",0) if sensors else 0]:
		if pid:
			check(not ("pid=%d," % pid) in "".join(lines),"Listening port during "+stage)
	print("Checked ports  ",stage)

func snap(id: String):
	await get_tree().process_frame
	if DisplayServer.get_name()!="headless":
		await RenderingServer.frame_post_draw
		var folder := OS.get_environment("VBR_SHOTS")
		if folder:
			get_viewport().get_texture().get_image().save_png(folder.path_join(id+".png"))

func wait_for_strava():
	var deadline := Time.get_ticks_msec()+6000
	while strava.waiting and Time.get_ticks_msec()<deadline:
		await get_tree().process_frame
	check(strava.waiting.is_empty(),"Strava helper timed out")

func check_strava():
	act("strava")
	await wait_for_strava()
	check(strava.visible and strava.screen=="setup" and strava.ride==logbook.ride_id(),"Open Strava for this ride")
	if strava.screen!="setup":
		strava.close()
		return
	await snap("strava_setup")
	if DisplayServer.get_name()=="headless":
		strava.request({"cmd":"begin","client_id":"12345"})
		await wait_for_strava()
		check(strava.screen=="authorize" and strava.url.begins_with("https://www.strava.com/oauth/authorize?"),"OAuth link")
		check(not strava.url.contains("secret") and strava.url.contains("activity%3Awrite"),"Minimum OAuth scope")
		strava.request({"cmd":"authorize","secret":"test","redirect":"invalid"})
		await wait_for_strava()
		check(strava.error and strava.screen=="authorize","Reject invalid redirect without network access")
	else:
		strava.display("authorize")
		await snap("strava_authorize")
		strava.display("ready")
		await snap("strava_review")
		strava.handle({"screen":"done","message":"Strava processed your ride.","activity_id":"9007199254740993"})
		check(strava.activity_url.ends_with("/9007199254740993"),"Activity link")
		await snap("strava_done")
	strava.close()
	check(not strava.visible,"Close Strava")

func connect_direto() -> bool:
	act("trainer")
	await get_tree().create_timer(1).timeout
	check_ports("scan")
	var deadline := Time.get_ticks_msec()+12000
	while sensors.scanning and Time.get_ticks_msec()<deadline:
		await get_tree().process_frame
	var targets = sensors.devices.filter(func(d): return d.name=="DIRETO XR")
	if targets.size()!=1 or sensors.trainer.id or sensors.hr.id:
		printerr("Expected one disconnected DIRETO XR. ",sensors.message)
		return false
	act("pair:trainer:"+targets[0].id)
	deadline = Time.get_ticks_msec()+25000
	while not sample.has("power_w") and Time.get_ticks_msec()<deadline:
		await get_tree().process_frame
	print("Trainer ",sensors.trainer.state," ",sample.get("power_source",""))
	if garmin:
		var belts = sensors.candidates("hr").filter(func(d): return d.name.begins_with("HRM-Dual"))
		if belts.size()!=1:
			printerr("Expected one HRM-Dual.")
			return false
		act("pair:hr:"+belts[0].id)
		deadline = Time.get_ticks_msec()+115000
		while sample.get("heart_rate_source")!="HR" and Time.get_ticks_msec()<deadline:
			await get_tree().process_frame
		print("HRM-Dual ",sensors.hr.state," ",sample.get("heart_rate_source",""))
		if sample.get("heart_rate_source")!="HR":
			return false
	return sample.has("power_w")

func simulate(power: int, age := 0):
	sensors.accept({"type":"sample","source":"FTMS","power_w":power,"cadence_rpm":86.5},Time.get_ticks_msec()-age)
	_process(0)

func check_ble_helper():
	var radio := preload("res://bluetooth.gd").new()
	check(radio.launch(),"Start the packaged Bluetooth helper")
	if radio.child.is_empty():
		return
	var pid: int = radio.child.pid
	radio.send({"cmd":"disconnect","role":"trainer","seq":radio.trainer.seq})
	var deadline := Time.get_ticks_msec()+12000
	while radio.message.is_empty() and Time.get_ticks_msec()<deadline:
		await get_tree().process_frame
		radio.poll()
	check(radio.message=="Device disconnected.","Offline Bluetooth helper response")
	radio.stop()
	check(radio.child.is_empty() and process_closed(pid),"Stop the packaged Bluetooth helper")

func process_closed(pid: int) -> bool:
	return not pid or OS.get_name()!="Linux" or not DirAccess.dir_exists_absolute("/proc/%d" % pid)

func run():
	check_ports("start")
	if real:
		if not await connect_direto():
			stop_sensors()
			get_tree().quit(1)
			return
	else:
		await check_ble_helper()
		demo = false
		sensors = SimulatedRadio.new()
		navigate("devices")
		sensors.accept({"type":"device","id":"bike","name":"DIRETO XR","roles":["trainer"],"capabilities":"FTMS + Cycling Power"},0)
		sensors.accept({"type":"device","id":"strap:1","name":"HRM-Dual","roles":["hr"],"capabilities":"Heart rate"},0)
		act("pair:trainer:bike")
		act("pair:hr:strap:1")
		check(sensors.hr.id=="strap:1" and sensors.trainer.id=="bike","Select both devices")
		act("disconnect:hr")
		check(not sensors.hr.id and sensors.trainer.id=="bike","Strap disconnect button")
		act("pair:hr:strap:1")
		sensors.accept({"type":"sample","source":"HR","role":"hr","heart_rate_bpm":123},Time.get_ticks_msec())
		simulate(180)
	await snap("devices")
	act("choose")
	if not real:
		include_hr = true
	act("start")
	check(page=="ride" and not demo,"Start a trainer ride")
	check(not include_hr,"Exclude heart rate at the start of each ride")
	if page!="ride":
		get_tree().quit(1)
		return
	automatic = real
	if real:
		await get_tree().create_timer(2.2).timeout
		check_ports("ride")
	else:
		advance(2.2)
	await snap("trainer")
	if garmin or not real:
		check(sample.get("heart_rate_source")=="HR" and sample.heart_rate_bpm>0,"Missing strap reading")
		sensors.disconnect_role("hr")
		sample = sensors.readings()
		check(sample.get("heart_rate_source")!="HR" and sample.has("power_w"),"Independent strap disconnect")
		var active_before := ride.active
		if real:
			await get_tree().create_timer(1.2).timeout
		else:
			advance(1.2)
		check(not ride.paused and ride.active>active_before and sample.has("power_w"),"Ride without a strap")
	act("view")
	if not real:
		simulate(0)
		advance(1.0)
		check(not ride.paused and ride.speed>0,"Coasting at 0 W")
		simulate(0,5000)
		check(ride.paused and missing,"Automatic pause")
		act("pause")
		check(ride.paused,"Block resume without power data")
		simulate(250)
		check(ride.paused and not missing,"No automatic resume")
	else:
		act("pause")
	var before := ride.distance
	act("view")
	var resume_at := Time.get_ticks_msec()+1100
	while Time.get_ticks_msec()<resume_at:
		await get_tree().process_frame
	check(ride.distance==before and ride.paused,"Pause and change view")
	act("pause")
	if real:
		await get_tree().create_timer(1.4).timeout
	else:
		advance(1.4)
	act("pause")
	act("finish")
	check(page=="summary","End before the finish")
	if DisplayServer.get_name()=="headless":
		act("fit")
		check(picker and picker.use_native_dialog and picker.file_mode==FileDialog.FILE_MODE_SAVE_FILE,"Save dialog")
		picker.file_selected.emit(OS.get_environment("VBR_OUTPUT"))
	else:
		export_fit(OS.get_environment("VBR_OUTPUT"))
	check(saved_fit!="" and not notice,"Could not save FIT. "+notice)
	if garmin or not real:
		act("with_hr")
		export_fit(OS.get_environment("VBR_OUTPUT").get_base_dir().path_join("hr.fit"))
		check(saved_fit.ends_with("hr.fit") and not notice,"Could not save heart rate")
	while photo and photo.pending:
		await get_tree().process_frame
	if DisplayServer.get_name()!="headless":
		check(photo!=null and photo.available() and photo.preview.get_size()==Vector2(1440,1440),"Packaged ride image")
	await snap("saved")
	if not real:
		await check_strava()
	print("Active time ",ride.active," elapsed ",logbook.elapsed()," distance ",ride.distance)
	var pid: int = sensors.child.get("pid",0)
	act("back")
	check(not sensors and process_closed(pid),"BLE shutdown")
	get_tree().quit(failures)
