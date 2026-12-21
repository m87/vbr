extends Node

const Route = preload("res://route.gd")
const Ride = preload("res://ride.gd")
const Side = preload("res://world/side.gd")
const Road = preload("res://world/road.gd")
const Screens = preload("res://ui/screens.gd")
const Workout = preload("res://workout.gd")
const RidePhoto = preload("res://ride_photo.gd")
const SETTINGS = "user://settings.cfg"
const FREERIDE_MINUTES := [0,15,30,45,60,90,120,-1]

var route := Route.new()
var gpx_course
var mode := "freeride"
var previous_mode := "freeride"
var plans := {"training":0,"freeride":0,"gpx":0,"ftp_test":0}
var ftp := 200
var ftp_set := false
var intensity := 100
var ceiling := 250
var draft_ftp := ""
var replace_ftp := true
var draft_limit := 250
var custom := [[180,55],[120,90],[60,55],[120,90],[120,50]]
var custom_index := 0
var workout := Workout.new()
var random_seed := randi()
var freeride_length := 0
var follow_demo := true
var test_interrupted := false
var test_saved := false
var effort_sum := 0.0
var photo: RidePhoto
var ride := Ride.new(route)
var screens := Screens.new()
var strava := preload("res://ui/strava_panel.gd").new()
var background := TextureRect.new()
var side := Side.new()
var road := Road.new()
var config := ConfigFile.new()
var textures := {}
var page := "home"
var overlay := ""
var demo := true
var low := false
var view := 0
var watts := 180
var mass := 85
var fov := 83
var sample := {}
var automatic := true
var sensors
var logbook
var missing := false
var pause_reason := ""
var include_hr := false
var saved_fit := ""
var notice := ""
var device_page := {"trainer":0,"hr":0}
var picker: FileDialog

func texture(id: String) -> Texture2D:
	if not textures.has(id):
		var image := Image.load_from_file("res://art/"+id+".png")
		image.generate_mipmaps()
		textures[id] = ImageTexture.create_from_image(image)
	return textures[id]

func _ready():
	get_window().min_size = Vector2i(896,504)
	if DisplayServer.get_name()!="headless":
		var icon := Image.new()
		if icon.load_svg_from_string(FileAccess.get_file_as_string("res://art/icon.svg"))==OK:
			DisplayServer.set_icon(icon)
	load_settings()
	configure_workout()
	var sky := CanvasLayer.new()
	sky.layer = 0
	add_child(sky)
	background.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	background.size = Vector2(1280,720)
	background.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	sky.add_child(background)
	var interface := CanvasLayer.new()
	interface.layer = 2
	add_child(interface)
	interface.add_child(side)
	add_child(road)
	screens.app = self
	screens.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	interface.add_child(screens)
	interface.add_child(strava)
	navigate("home")

func load_settings():
	if config.load(SETTINGS)!=OK and config.load(OS.get_user_data_dir().get_base_dir().path_join("mountain-pass/settings.cfg"))!=OK:
		var legacy := ConfigFile.new()
		if legacy.load(OS.get_user_data_dir().get_base_dir().path_join("przelecz/ustawienia.cfg"))==OK:
			var keys := {"view":"widok","mass":"masa","fov":"fov","low_detail":"proste"}
			for key in keys:
				var old_key: String = keys[key]
				if legacy.has_section_key("jazda",old_key):
					config.set_value("ride",key,legacy.get_value("jazda",old_key))
	view = clampi(config.get_value("ride","view",0),0,2)
	mass = clampi(config.get_value("ride","mass",85),35,250)
	fov = clampi(config.get_value("ride","fov",83),60,110)
	low = bool(config.get_value("ride","low_detail",false))
	ftp_set = config.has_section_key("power","ftp")
	ftp = clampi(config.get_value("power","ftp",200),1,1000)
	ceiling = clampi(config.get_value("power","ceiling",250),50,800)
	intensity = clampi(config.get_value("power","intensity",100),50,120)
	freeride_length = maxi(0,FREERIDE_MINUTES.find(config.get_value("power","freeride_minutes",0)))
	var blocks = config.get_value("power","custom",[])
	if blocks is Array and not blocks.is_empty() and blocks.size()<=40:
		for block in blocks:
			if not block is Array or block.size()!=2 or not block[0] is int or not block[1] is int or block[0]<15 or block[0]>3600 or block[1]<20 or block[1]>180:
				return
		custom = blocks

func save():
	config.set_value("ride","view",view)
	config.set_value("ride","mass",mass)
	config.set_value("ride","fov",fov)
	config.set_value("ride","low_detail",low)
	if ftp_set:
		config.set_value("power","ftp",ftp)
	config.set_value("power","ceiling",ceiling)
	config.set_value("power","intensity",intensity)
	config.set_value("power","freeride_minutes",FREERIDE_MINUTES[freeride_length])
	config.set_value("power","custom",custom)
	config.save(SETTINGS)

func configure_workout():
	workout.configure(mode,ftp,plans[mode],intensity,random_seed,custom)
	if mode=="freeride":
		workout.duration = maxi(0,FREERIDE_MINUTES[freeride_length]*60)

func goal() -> Dictionary:
	return workout.info(ride.active,route.slope(ride.distance))

func choose_mode(next: String):
	if next=="ftp_test" and mode!="ftp_test":
		previous_mode = mode
	mode = next
	if mode=="ftp_test" and sensors:
		sensors.release_control()
	route = gpx_course if mode=="gpx" and gpx_course else Route.new()
	configure_workout()
	notice = ""
	screens.focus = -1

func can_control() -> bool:
	return not demo and sensors!=null and ftp_set and mode!="ftp_test" and sensors.resistance.available and ceiling>=sensors.resistance.minimum

func enable_control():
	if sensors and sensors.resistance.enabled:
		sensors.release_control()
	elif can_control():
		sensors.resistance.arm()
	elif not ftp_set:
		act("ftp")
	else:
		notice = "ERG requires a connected trainer with FTMS target power support."

func open_ftp():
	draft_ftp = str(ftp)
	replace_ftp = true
	draft_limit = ceiling
	overlay = "ftp"
	screens.focus = -1
	notice = ""

func apply_ftp(value: int):
	if value<1 or value>1000:
		notice = "Enter an FTP between 1 and 1000 W."
		return
	ftp = value
	ftp_set = true
	if overlay=="ftp":
		ceiling = draft_limit
		overlay = ""
	if page!="summary":
		configure_workout()
	save()
	notice = ""
	screens.focus = -1

func estimate() -> int:
	if mode!="ftp_test" or test_interrupted or not ride.finished:
		return 0
	return workout.estimated_ftp()

func navigate(next: String):
	page = next
	overlay = ""
	notice = ""
	if page=="home" or demo:
		stop_sensors()
	if page=="home" and mode=="ftp_test":
		choose_mode(previous_mode)
	if page=="devices" and sensors:
		sensors.release_control()
	screens.focus = -1
	screens.pressed = ""
	refresh()

func start(reference := false):
	notice = ""
	if not demo and mode=="ftp_test":
		sensors.release_control()
	if not demo:
		sample = sensors.readings()
		if not sample.has("power_w"):
			navigate("devices")
			notice = "Wait for a power reading from the trainer."
			return
	configure_workout()
	if reference:
		follow_demo = false
	ride = Ride.new(route,85 if reference else mass,7.6 if reference else 0.0)
	ride.duration = 0 if reference else workout.duration
	route.repeating = ride.duration>0 or (not reference and mode=="freeride" and FREERIDE_MINUTES[freeride_length]<0)
	test_interrupted = false
	test_saved = false
	photo = null
	effort_sum = 0.0
	saved_fit = ""
	include_hr = false
	pause_reason = ""
	missing = false
	if demo:
		sample = Ride.demo(watts,0)
	else:
		logbook = load("res://logbook.gd").new()
		logbook.begin(route,mass,sample)
		if logbook.error:
			notice = logbook.error
			return
	ride.second.connect(record_second)
	navigate("ride")

func record_second():
	var seconds := roundi(ride.active)
	var average: float = ride.power_seconds[-1]
	if mode=="ftp_test":
		workout.record_second(seconds,average)
		if seconds>300:
			effort_sum += average
	if demo:
		if follow_demo and mode!="ftp_test" and not ride.finished:
			sample.merge(Ride.demo(goal().target_w,ride.active),true)
		return
	logbook.record(ride,sample)
	if logbook.error:
		notice = logbook.error

func finish():
	if not demo:
		sensors.release_control()
		logbook.event("finish",ride,sample)
	navigate("summary")
	if not demo:
		notice = logbook.error
		photo = RidePhoto.new(ride,mode,plans[mode])
		prepare_photo(photo)

func prepare_photo(current: RidePhoto):
	await current.generate(self,texture("cover"))
	if photo==current:
		screens.queue_redraw()
		if strava.visible and strava.photo==current:
			strava.photo_ready()

func toggle_pause():
	if mode=="ftp_test" and not ride.paused and ride.active>=300 and not ride.finished:
		test_interrupted = true
	if not demo:
		if ride.paused and not sensors.readings().has("power_w"):
			pause_reason = "No power data. Waiting for the trainer…"
			sensors.recover()
			return
		if not ride.paused:
			sensors.release_control(missing)
		logbook.event("resume" if ride.paused else "pause",ride,sample)
	ride.paused = not ride.paused
	if not ride.paused:
		pause_reason = ""
	overlay = "pause" if ride.paused else ""
	screens.focus = -1

func stop_sensors():
	if sensors:
		sensors.stop()
		sensors = null

func _exit_tree():
	if not demo and page=="ride" and logbook:
		logbook.event("finish",ride,sample)
	stop_sensors()

func pick_file(exporting: bool):
	if picker:
		return
	picker = FileDialog.new()
	add_child(picker)
	picker.access = FileDialog.ACCESS_FILESYSTEM
	picker.use_native_dialog = true
	picker.current_dir = OS.get_system_dir(OS.SYSTEM_DIR_DOCUMENTS)
	picker.canceled.connect(close_picker)
	if exporting:
		picker.title = "Save FIT file"
		picker.file_mode = FileDialog.FILE_MODE_SAVE_FILE
		picker.add_filter("*.fit","FIT activity")
		picker.current_file = "vbr-"+Time.get_datetime_string_from_system().replace(":","-")+".fit"
		picker.file_selected.connect(export_fit)
	else:
		picker.title = "Load elevation profile"
		picker.file_mode = FileDialog.FILE_MODE_OPEN_FILE
		picker.add_filter("*.gpx,*.GPX","GPX track")
		picker.file_selected.connect(import_gpx)
	picker.popup_centered_ratio(0.7)

func close_picker():
	if picker:
		picker.queue_free()
		picker = null

func import_gpx(path: String):
	close_picker()
	var result: Dictionary = load("res://gpx.gd").read(path)
	notice = result.get("error","")
	if not notice:
		gpx_course = Route.new(result.points,path.get_file().get_basename().left(120))
		choose_mode("gpx")
	refresh()

func export_fit(path: String):
	close_picker()
	if demo or not logbook:
		return
	if path.get_extension().to_lower()!="fit":
		path += ".fit"
		if FileAccess.file_exists(path):
			notice = "That file already exists. Choose another name."
			refresh()
			return
	notice = logbook.save_fit(path,include_hr)
	if not notice:
		saved_fit = path
	refresh()

func refresh():
	side.visible = page=="ride" and view==0
	road.visible = page=="ride" and view==1
	road.camera.current = road.visible
	background.visible = side.visible
	if side.visible:
		background.texture = texture("valley")
		side.show_frame(route,ride.frame(),low)
	elif road.visible:
		road.backdrop.texture = texture("peaks")
		road.show_frame(route,ride.frame().distance,fov,low)
	screens.queue_redraw()

func _process(dt):
	if sensors:
		sensors.poll()
		if page in ["devices","setup","ride","intervals"]:
			if sensors.resistance.enabled and not sensors.readings().has("power_w"):
				sensors.release_control()
			sensors.recover("hr")
			sensors.recover("trainer")
		if page in ["setup","summary"]:
			screens.queue_redraw()
		if page=="devices":
			sample = sensors.readings()
			screens.queue_redraw()
		elif page=="ride":
			sample = sensors.readings()
			missing = not sample.has("power_w")
			if missing:
				if not ride.paused:
					toggle_pause()
				pause_reason = "Power signal lost. Reconnecting…"
			elif pause_reason:
				pause_reason = "Power is back. You can resume your ride."
			if ride.paused:
				screens.queue_redraw()
	if automatic:
		advance(dt)

func advance(dt: float):
	if page!="ride" or ride.paused:
		return
	if demo:
		sample = Ride.demo(goal().target_w if follow_demo and mode!="ftp_test" else watts,ride.active)
	elif can_control() and sensors.resistance.enabled:
		sensors.control_power(sample,goal().target_w,ceiling)
	ride.advance(dt,sample)
	if ride.finished:
		finish()
	else:
		refresh()

func act(id: String):
	if page=="devices" and id.contains(":"):
		var parts := id.split(":",true,2)
		var role := parts[1]
		if role not in sensors.links:
			return
		match parts[0]:
			"pair":
				notice = ""
				sensors.select(role,parts[2])
			"disconnect": sensors.disconnect_role(role)
			"more": device_page[role] += 1
			"less": device_page[role] -= 1
		sample = sensors.readings()
		screens.queue_redraw()
		return
	if id.begins_with("mode:"):
		choose_mode(id.get_slice(":",1))
		refresh()
		return
	if id.begins_with("plan:"):
		plans[mode] = int(id.get_slice(":",1))
		configure_workout()
		refresh()
		return
	match id:
		"ftp": open_ftp()
		"save_ftp": apply_ftp(int(draft_ftp))
		"ftp_test":
			overlay = ""
			choose_mode("ftp_test")
			if page=="home":
				act("trainer")
		"use_test":
			if not demo and page=="summary" and estimate()>0 and estimate()<=1000:
				apply_ftp(estimate())
				test_saved = true
		"ftp_less","ftp_more": draft_ftp = str(clampi(int(draft_ftp)+(1 if id=="ftp_more" else -1),1,1000))
		"limit_less","limit_more": draft_limit = clampi(draft_limit+(10 if id=="limit_more" else -10),50,800)
		"intensity_less","intensity_more":
			intensity = clampi(intensity+(5 if id=="intensity_more" else -5),50,120)
			configure_workout()
			save()
		"reroll":
			random_seed = randi()
			configure_workout()
		"length_less","length_more":
			freeride_length = posmod(freeride_length+(1 if id=="length_more" else -1),FREERIDE_MINUTES.size())
			configure_workout()
			save()
		"control":
			if demo:
				follow_demo = not follow_demo
			else:
				enable_control()
		"disarm":
			if sensors:
				sensors.release_control()
		"edit":
			plans.training = 3
			custom_index = 0
			configure_workout()
			navigate("intervals")
		"block_prev","block_next","block_add","block_remove","time_more","time_less","level_more","level_less":
			edit_interval(id)
		"trainer":
			demo = false
			sample = {}
			sensors = load("res://bluetooth.gd").new()
			device_page = {"trainer":0,"hr":0}
			sensors.begin()
			navigate("devices")
		"scan":
			notice = ""
			device_page = {"trainer":0,"hr":0}
			sensors.scan()
		"demo":
			demo = true
			navigate("setup")
		"back":
			if overlay=="ftp":
				overlay = ""
				notice = ""
				screens.focus = -1
			elif overlay=="help":
				overlay = "pause" if page=="ride" else ""
				screens.focus = -1
			elif page=="intervals":
				navigate("setup")
			elif page=="ride":
				act("pause")
			elif page=="setup" and not demo:
				navigate("devices")
			else:
				navigate("home")
		"help":
			overlay = "help"
			screens.focus = -1
		"strava":
			if page=="home":
				strava.open()
			elif page=="summary" and not demo and logbook and logbook.ride_id():
				strava.open(logbook.ride_id(),include_hr,photo)
		"show_photo","copy_photo","retry_photo":
			if page=="summary" and not demo and photo:
				if id=="retry_photo":
					prepare_photo(photo)
				elif not photo.available():
					notice = "Image not found. Save the image again."
				elif id=="show_photo":
					if OS.shell_show_in_file_manager(photo.path)!=OK:
						notice = "Could not open the folder. Copy the file path instead."
				else:
					DisplayServer.clipboard_set(photo.path)
					photo.copied = true
		"copy": DisplayServer.clipboard_set(Screens.UPLOAD)
		"full":
			get_window().mode = Window.MODE_WINDOWED if get_window().mode==Window.MODE_FULLSCREEN else Window.MODE_FULLSCREEN
		"close": get_tree().quit()
		"builtin":
			gpx_course = null
			choose_mode("gpx")
		"gpx": pick_file(false)
		"with_hr": include_hr = not include_hr
		"fit":
			if not demo:
				pick_file(true)
		"folder": OS.shell_show_in_file_manager(saved_fit)
		"lighter","heavier":
			mass = clampi(mass+(1 if id=="heavier" else -1),35,250)
			save()
		"view0","view1","view2","view":
			view = (view+1)%3 if id=="view" else id.right(1).to_int()
			save()
		"low":
			low = not low
			save()
		"start","replay": start()
		"pause": toggle_pause()
		"finish": finish()
		"choose":
			if page=="summary" and mode=="ftp_test":
				choose_mode(previous_mode)
			if mode=="freeride":
				random_seed = randi()
			configure_workout()
			navigate("setup")
	refresh()

func edit_interval(id: String):
	var block: Array = custom[custom_index]
	match id:
		"block_prev": custom_index = posmod(custom_index-1,custom.size())
		"block_next": custom_index = (custom_index+1)%custom.size()
		"block_add":
			if custom.size()<40:
				custom_index += 1
				custom.insert(custom_index,block.duplicate())
		"block_remove":
			if custom.size()>1:
				custom.remove_at(custom_index)
				custom_index = mini(custom_index,custom.size()-1)
		"time_less","time_more": block[0] = clampi(block[0]+(15 if id=="time_more" else -15),15,3600)
		"level_less","level_more": block[1] = clampi(block[1]+(5 if id=="level_more" else -5),20,180)
	configure_workout()
	save()

func hit() -> String:
	for item in screens.targets:
		if item[0].has_point(screens.mouse):
			return item[1]
	return ""

func drag():
	for item in screens.targets:
		if item[1]!=screens.pressed:
			continue
		var r: Rect2 = item[0]
		var f := clampf((screens.mouse.x-r.position.x)/r.size.x,0,1)
		if item[1]=="power":
			follow_demo = false
			watts = roundi(500*f)
		if item[1]=="fov":
			fov = 60+roundi(50*f)

func adjust(id: String, delta: int):
	if id=="fov":
		fov = clampi(fov+delta,60,110)
		save()
	elif id=="power" and demo:
		if follow_demo and mode!="ftp_test":
			watts = clampi(sample.get("power_w",watts),0,500)
			follow_demo = false
		watts = clampi(watts+delta*5,0,500)
	elif id in ["ftp_more","ftp_less","limit_more","limit_less","intensity_more","intensity_less","level_more","level_less","time_more","time_less","length_more","length_less"]:
		act(id.get_slice("_",0)+("_more" if delta>0 else "_less"))
	elif id in ["lighter","heavier"]:
		act("heavier" if delta>0 else "lighter")
	screens.queue_redraw()

func _input(event):
	if strava.visible:
		if event.is_action_pressed("ui_cancel"):
			strava.close()
			get_viewport().set_input_as_handled()
		return
	if picker:
		return
	if event is InputEventMouse:
		screens.mouse = event.position
		var id := hit()
		Input.set_default_cursor_shape(Input.CURSOR_ARROW if id=="" else Input.CURSOR_POINTING_HAND)
		if event is InputEventMouseButton:
			if event.button_index==MOUSE_BUTTON_LEFT:
				if event.pressed:
					screens.focus = -1
					screens.pressed = id
				else:
					if id==screens.pressed and id!="":
						act(id)
					if screens.pressed=="fov":
						save()
					screens.pressed = ""
			elif event.pressed and event.button_index in [MOUSE_BUTTON_WHEEL_UP,MOUSE_BUTTON_WHEEL_DOWN]:
				adjust(id,1 if event.button_index==MOUSE_BUTTON_WHEEL_UP else -1)
		if screens.pressed in ["power","fov"]:
			drag()
		screens.queue_redraw()
	if event is InputEventKey and event.pressed:
		var code = event.keycode
		var count := screens.targets.size()
		var selected: String = screens.targets[screens.focus][1] if screens.focus>=0 and screens.focus<count else ""
		if event.echo and code not in [KEY_LEFT,KEY_RIGHT,KEY_UP,KEY_DOWN]:
			return
		if overlay=="ftp":
			if event.unicode>=48 and event.unicode<=57:
				if replace_ftp:
					draft_ftp = ""
				replace_ftp = false
				draft_ftp = (draft_ftp+char(event.unicode)).left(4)
			elif code==KEY_BACKSPACE:
				replace_ftp = false
				draft_ftp = draft_ftp.left(-1)
			elif code in [KEY_ESCAPE,KEY_ENTER,KEY_KP_ENTER]:
				act("back" if code==KEY_ESCAPE else (selected if selected else "save_ftp"))
			elif code in [KEY_UP,KEY_DOWN,KEY_LEFT,KEY_RIGHT]:
				adjust(selected if selected.begins_with("limit_") else "ftp_more",1 if code in [KEY_UP,KEY_RIGHT] else -1)
			if code not in [KEY_TAB,KEY_F11]:
				screens.queue_redraw()
				return
		match code:
			KEY_R:
				if page=="ride":
					act("disarm")
			KEY_F11: act("full")
			KEY_ESCAPE: act("help" if page=="home" and not overlay else "back")
			KEY_TAB:
				if count:
					screens.focus = posmod(screens.focus+(-1 if event.shift_pressed else 1),count)
					screens.queue_redraw()
			KEY_ENTER,KEY_KP_ENTER:
				if selected:
					act(selected)
				elif overlay=="help":
					act("back")
				elif page in ["ride","setup"]:
					act("pause" if page=="ride" else "start")
			KEY_SPACE:
				if page in ["ride","setup"] and overlay!="help":
					act("pause" if page=="ride" else "start")
			KEY_V:
				if page in ["ride","setup"] and overlay!="help":
					act("view")
			KEY_UP,KEY_RIGHT,KEY_DOWN,KEY_LEFT:
				var direction := 1 if code in [KEY_RIGHT,KEY_UP] else -1
				if page=="ride" and not overlay:
					adjust("power",direction)
				elif page=="setup" and not overlay:
					adjust("fov" if selected=="fov" else "heavier",direction)
