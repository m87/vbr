extends RefCounted

const Runtime = preload("res://runtime.gd")

var error := ""
var _path := ""
var _file: FileAccess
var _utc := 0.0
var _start := 0
var _last_active := 0.0
var _pause_tick := -1
var _paused_time := 0.0
var _end := -1.0

func begin(route, mass, sample):
	error = ""
	_file = null
	_start = Time.get_ticks_usec()
	_utc = Time.get_unix_time_from_system()
	_last_active = 0.0
	_pause_tick = -1
	_paused_time = 0.0
	_end = -1.0
	var folder := OS.get_user_data_dir().path_join("rides")
	_path = folder.path_join("%d-%s.jsonl" % [int(_utc), Crypto.new().generate_random_bytes(8).hex_encode()])
	if DirAccess.make_dir_recursive_absolute(folder) == OK:
		_file = FileAccess.open(_path, FileAccess.WRITE)
	if not _file:
		error = "Could not create the ride log."
		return
	if not Runtime.protect_file(_path):
		_file = null
		DirAccess.remove_absolute(_path)
		error = "Could not set private permissions on the ride log."
		return
	_write({"kind":"start", "utc":_utc, "mass":mass})
	_point(0.0, 0.0, 0.0, route.height(0.0), sample)

func _write(data: Dictionary):
	if error or not _file:
		return
	_file.store_line(JSON.stringify(data))
	_file.flush()
	if _file.get_error() != OK:
		error = "Could not save the ride log."

func _point(active: float, distance: float, speed: float, altitude: float, sample: Dictionary):
	var data := {"kind":"record", "utc":_utc+_elapsed_at(active), "active":active,
		"distance":distance, "speed":speed, "altitude":altitude}
	for field in ["power_w","cadence_rpm","heart_rate_bpm"]:
		if sample.get(field) != null:
			data[field] = sample[field]
			var source: String = field.get_slice("_",0)+"_source"
			if field == "heart_rate_bpm":
				source = "heart_rate_source"
			if sample.has(source):
				data[source] = sample[source]
	_write(data)

func record(ride, sample):
	if _end >= 0 or _pause_tick >= 0 or ride.active <= _last_active:
		return
	_last_active = ride.active
	if sample.get("power_w") != null:
		_point(ride.active, ride.distance, ride.speed, ride.route.height(ride.distance), sample)

func event(kind, ride, sample):
	if _end >= 0:
		return
	var now := Time.get_ticks_usec()
	match kind:
		"pause":
			if _pause_tick >= 0:
				return
			record(ride,sample)
			_pause_tick = now
		"resume":
			if _pause_tick < 0:
				return
			_paused_time += (now-_pause_tick)/1e6
			_pause_tick = -1
		"finish":
			record(ride,sample)
			if _pause_tick >= 0:
				_paused_time += (now-_pause_tick)/1e6
				_pause_tick = -1
			_end = _elapsed_at(ride.active)
		_:
			return
	var duration := _end if _end >= 0 else _elapsed_at(ride.active)
	_write({"kind":kind, "utc":_utc+duration, "active":ride.active,
		"elapsed":duration, "distance":ride.distance,"ascent":ride.ascent})
	if kind == "finish":
		_file = null

func _elapsed_at(active: float) -> float:
	return maxf(active+_paused_time, (Time.get_ticks_usec()-_start)/1e6)

func elapsed() -> float:
	return _end if _end >= 0 else (Time.get_ticks_usec()-_start)/1e6

func ride_id() -> String:
	return _path.get_file() if _end>=0 and not error else ""

func save_fit(path: String, include_hr: bool) -> String:
	if error:
		return error
	if _end < 0:
		return "Finish the ride first."
	var command := Runtime.helper("export_fit")
	var args: PackedStringArray = command[1]
	args.append_array([_path, path])
	if include_hr:
		args.append("--include-hr")
	if OS.execute(command[0],args,[],true) != 0:
		return "Could not save the FIT file."
	return ""
