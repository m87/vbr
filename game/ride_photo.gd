extends RefCounted

const Runtime = preload("res://runtime.gd")

const Poster = preload("res://ui/ride_poster.gd")
const Workout = preload("res://workout.gd")
const BARS := 108

var distance: float
var active: float
var ascent: float
var speed: float
var average: float
var peak: float
var subtitle: String
var elevation := PackedFloat64Array()
var power := PackedFloat64Array()
var preview: Texture2D
var path := ""
var error := ""
var pending := false
var copied := false

func _init(ride,mode: String,plan: int):
	distance = ride.distance
	active = ride.active
	ascent = ride.ascent
	speed = 3.6*distance/maxf(active,0.01)
	average = ride.power_sum/maxi(ride.ticks,1)
	peak = ride.peak_power
	match mode:
		"training": subtitle = "Training   /   "+Workout.plans(mode)[plan]
		"freeride": subtitle = "Freeride   /   "+Workout.plans(mode)[plan]
		"gpx": subtitle = "GPX ride" if ride.route.imported else "Pine Pass"
		"ftp_test": subtitle = "FTP test"
	for i in 721:
		elevation.append(ride.route.height(distance*i/720.0))
	var values: PackedFloat64Array = ride.power_trace()
	for i in BARS:
		var start := active*i/BARS
		var end := active*(i+1)/BARS
		var energy := 0.0
		for j in range(floori(start),mini(ceili(end),values.size())):
			energy += values[j]*(minf(j+1,end)-maxf(j,start))
		power.append(energy/(end-start) if end>start else 0.0)

func available() -> bool:
	return not path.is_empty() and FileAccess.file_exists(path)

func generate(parent: Node,cover: Texture2D):
	if pending or available():
		return
	pending = true
	path = ""
	error = ""
	copied = false
	if DisplayServer.get_name()=="headless":
		error = "Image export requires a desktop window."
	else:
		var viewport := SubViewport.new()
		viewport.size = Vector2i(Poster.SIDE,Poster.SIDE)
		viewport.disable_3d = true
		viewport.render_target_update_mode = SubViewport.UPDATE_ONCE
		var poster := Poster.new()
		poster.summary = self
		poster.cover = cover
		viewport.add_child(poster)
		parent.add_child(viewport)
		await RenderingServer.frame_post_draw
		var image := viewport.get_texture().get_image()
		viewport.queue_free()
		if not image or image.is_empty():
			error = "Could not render the ride image."
		else:
			if not save(image):
				error = "Could not save the image. Check disk space."
			image.generate_mipmaps()
			preview = ImageTexture.create_from_image(image)
	pending = false

func save(image: Image) -> bool:
	var folder := OS.get_user_data_dir().path_join("summaries")
	if DirAccess.make_dir_recursive_absolute(folder)!=OK:
		return false
	var name := "vbr-"+Time.get_datetime_string_from_system().replace(":","-")
	name += "-"+Crypto.new().generate_random_bytes(4).hex_encode()+".jpg"
	var target := folder.path_join(name)
	var temp := target+".tmp"
	var jpg := image.save_jpg_to_buffer(0.96)
	if jpg.is_empty():
		return false
	var file := FileAccess.open(temp,FileAccess.WRITE)
	if not file:
		return false
	var ok := Runtime.protect_file(temp)
	if ok:
		file.store_buffer(jpg)
		file.flush()
		ok = file.get_error()==OK and file.get_length()==jpg.size()
	file.close()
	if not ok or DirAccess.rename_absolute(temp,target)!=OK:
		DirAccess.remove_absolute(temp)
		return false
	path = target
	return true
