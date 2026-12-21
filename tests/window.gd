extends SceneTree

var app
var output := ""
var failures := 0

func _initialize():
	run.call_deferred()

func check(ok: bool, message: String):
	if not ok:
		printerr(message)
		failures += 1

func snap(id: String):
	await process_frame
	if DisplayServer.get_name()!="headless":
		await process_frame
		await process_frame
		await RenderingServer.frame_post_draw
		if output:
			check(root.get_texture().get_image().save_png(output+"/"+id+".png")==OK,id)

func key(code: Key):
	var event := InputEventKey.new()
	event.keycode = code
	event.pressed = true
	app._input(event)

func check_geometry():
	var horizon := -1.0
	for s in [0.0,55.0,110.0]:
		var slope: float = app.route.slope(s)
		app.side.show_frame(app.route,{"distance":s,"cranks":0.0},false)
		var rider = app.side.rider
		var projected: float = -tan(rider.rotation)*app.side.SCALE/app.side.vertical
		check(absf(projected-slope)<0.00001,"rider angle")
		check(absf(rider.position.y-app.side.level(rider.position.x))<0.001,"road contact")
		app.road.show_frame(app.route,s,app.fov,false)
		var left := maxf(0,s-0.5)
		var right: float = s+0.5
		var rise: float = app.road.center(right).y-app.road.center(left).y
		check(absf(rise/(right-left)-slope)<0.0001,"3D road grade")
		var camera = app.road.camera
		check(absf(camera.position.y-app.route.height(s)-app.road.EYE)<0.00001,"camera height")
		var y: float = camera.unproject_position(camera.position+Vector3.FORWARD*50).y
		if horizon<0:
			horizon = y
		check(absf(horizon-y)<0.001,"stable horizon")
		var value: String = app.screens.grade(slope)
		check(value==["+6.0","0.0","−6.0"][roundi(s/55)],"dashboard reading")

func run():
	if OS.get_cmdline_user_args().size():
		output = OS.get_cmdline_user_args()[0]
		DirAccess.make_dir_recursive_absolute(output)
	app = load("res://main.tscn").instantiate()
	app.automatic = false
	root.add_child(app)
	app.view = 0
	await snap("home")
	app.act("demo")
	app.freeride_length = 0
	app.configure_workout()
	await snap("setup")
	if DisplayServer.get_name()=="headless":
		app.act("gpx")
		check(app.picker.use_native_dialog and app.picker.file_mode==FileDialog.FILE_MODE_OPEN_FILE,"GPX file dialog")
		app.picker.canceled.emit()
	key(KEY_SPACE)
	app.advance(8)
	await snap("side")
	var dist: float = app.ride.distance
	check(dist>1 and app.side.visible,"start")
	key(KEY_V)
	await snap("road")
	check(app.road.visible and app.ride.distance==dist,"switch view")
	key(KEY_SPACE)
	await snap("pause")
	app.advance(30)
	check(app.ride.paused and app.ride.distance==dist,"pause")
	key(KEY_V)
	key(KEY_SPACE)
	check(not app.ride.paused and app.ride.distance==dist,"resume")
	check(not app.road.visible and not app.side.visible and app.view==2,"Metrics only")
	await snap("meter")
	app.advance(1200)
	check(app.page=="summary" and app.ride.distance==4000,"Finish")
	await snap("summary")
	for item in app.screens.targets:
		check(item[1] not in ["fit","strava"],"no demo export")
	app.act("strava")
	check(not app.strava.visible,"No Strava upload for demo rides")
	app.act("help")
	await snap("help")
	app.view = 0
	app.route = app.Route.new(app.Route.MOUNTAIN,"Reference segment",true)
	app.watts = 200
	app.start(true)
	var patch := PackedByteArray()
	for t in [0,6,16]:
		app.advance(t-app.ride.active)
		await snap("side%d"%t)
		if DisplayServer.get_name()!="headless":
			var image := root.get_texture().get_image()
			var area := Rect2i(0.39*image.get_width(),0.275*image.get_height(),0.22*image.get_width(),0.11*image.get_height())
			var pixels := image.get_region(area).get_data()
			if not patch.is_empty():
				check(patch==pixels,"background stays still")
			patch = pixels
		var d: float = app.ride.distance
		key(KEY_V)
		await snap("road%d"%t)
		print(t," s   ",d," m   ",app.ride.speed*3.6," km/h")
		check(d==app.ride.distance and abs(app.road.camera.global_basis.z.y)<0.00001,"Horizon")
		key(KEY_V)
		key(KEY_V)
	key(KEY_V)
	check_geometry()
	quit(failures)
