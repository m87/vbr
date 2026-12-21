extends SceneTree

const Photo = preload("res://ride_photo.gd")
const Route = preload("res://route.gd")
const Ride = preload("res://ride.gd")

class Trainer extends "res://bluetooth.gd":
	func launch() -> bool:
		return true

	func send(_packet: Dictionary):
		pass

var app
var failures := 0
var folder := ""

func check(ok: bool, label: String):
	if not ok:
		push_error(label)
		failures += 1

func check_data():
	var route = Route.new([[0,40],[100,45],[1000,190]],"PRIVATE GPX")
	var ride := Ride.new(route)
	var photo = Photo.new(ride,"gpx",0)
	check(photo.average==0 and photo.speed==0 and photo.power.count(0.0)==108,"Stationary ride")
	ride.advance(1.0,{"power_w":200,"heart_rate_bpm":170})
	ride.paused = true
	ride.advance(4.0,{"power_w":400})
	ride.paused = false
	ride.advance(0.5,{"power_w":0})
	photo = Photo.new(ride,"gpx",0)
	check(photo.subtitle=="GPX ride","Exclude private file name")
	check(photo.active==1.5 and photo.peak==200 and is_equal_approx(photo.average,200/1.5),"Measured power with pause")
	check(is_equal_approx(photo.power[71],200) and photo.power[72]==0,"Include partial second and zero power")
	check(photo.elevation[0]==route.height(0) and photo.elevation[-1]==route.height(ride.distance),"Only the ridden profile")
	check(photo.elevation[-1]<41,"No remaining route in chart")

func snap(id: String):
	while app.photo.pending:
		await process_frame
	await process_frame
	await RenderingServer.frame_post_draw
	if folder:
		check(root.get_texture().get_image().save_png(folder.path_join(id+".png"))==OK,id)

func _initialize():
	run.call_deferred()

func run():
	check_data()
	if OS.get_cmdline_user_args().size():
		folder = OS.get_cmdline_user_args()[0]
		DirAccess.make_dir_recursive_absolute(folder)
	app = load("res://main.tscn").instantiate()
	app.automatic = false
	root.add_child(app)
	app.view = 2
	app.act("demo")
	app.act("start")
	app.advance(2)
	app.act("finish")
	check(app.photo==null,"No photo export for demo")
	app.act("back")
	app.demo = false
	app.sensors = Trainer.new()
	app.sensors.accept({"type":"sample","source":"FTMS","power_w":120},Time.get_ticks_msec())
	app.act("choose")
	app.act("mode:training")
	app.act("plan:2")
	app.act("start")
	for sec in app.ride.duration:
		var w := 105.0+minf(67,sec/3.5)
		if sec>=300:
			w = 287 if sec<900 and (sec-300)%240<120 else 136
		if sec>=900:
			w -= (sec-900)*0.27
		var variation := 15*sin(sec/10.0)+12*sin(sec/6.0)+22*sin(sec/31.0)
		app.sample = {"power_w":roundi(w+variation),"heart_rate_bpm":142}
		app.advance(1)
	check(app.page=="summary" and app.photo!=null,"Photo created at finish")
	var photo = app.photo
	check(photo.active==1080 and photo.distance>4000,"Timed session")
	check(photo.subtitle=="Training   /   Short intervals","Mode and plan")
	check(is_equal_approx(photo.elevation[-1],app.route.height(photo.distance)),"Multiple laps")
	var total := 0.0
	for watts in photo.power:
		total += watts
	check(is_equal_approx(total/photo.power.size(),photo.average),"Chart matches actual average")
	if DisplayServer.get_name()!="headless":
		await snap("ride-photo")
		check(photo.available() and not photo.error and photo.preview!=null,"JPEG export")
		var buttons: Array = app.screens.targets.map(func(target): return target[1])
		check("show_photo" in buttons and "copy_photo" in buttons,"Summary photo controls")
		if photo.available():
			var jpg := Image.load_from_file(photo.path)
			check(jpg.get_size()==Vector2i(1440,1440),"Full resolution image")
			if OS.get_name()!="Windows":
				check(FileAccess.get_unix_permissions(photo.path)==384,"Private JPG")
			check(jpg.get_pixel(10,1230).g<0.25 and jpg.get_pixel(1080,180).g>0.5,"Rendered artwork")
			var path: String = photo.path
			if folder:
				check(DirAccess.copy_absolute(path,folder.path_join("vbr-example.jpg"))==OK,"Example copy")
			app.act("with_hr")
			check(app.photo.path==path,"Heart rate toggle leaves JPG unchanged")
			app.strava.ride = app.logbook.ride_id()
			app.strava.photo = photo
			app.strava.show()
			app.strava.handle({"screen":"ready"})
			await snap("upload-review")
			app.strava.handle({"screen":"done","message":"Strava processed your ride.","activity_id":"123456789"})
			await snap("upload-done")
			app.strava.close()
			DirAccess.remove_absolute(path)
			app.act("retry_photo")
			await snap("ride-photo-retry")
			check(photo.path!=path and photo.available(),"Recover a missing image")
	app.act("choose")
	app.sensors.accept({"type":"sample","source":"FTMS","power_w":0},Time.get_ticks_msec())
	app.act("start")
	check(app.photo==null,"New ride does not reuse a previous image")
	app.advance(0.25)
	app.act("finish")
	if DisplayServer.get_name()!="headless":
		await snap("zero-power")
		check(app.photo.available() and app.photo.path!=photo.path,"Independent early finish")
	app.act("back")
	print("Ride photo checks, failures ",failures)
	quit(failures)
