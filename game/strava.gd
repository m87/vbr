extends RefCounted

const Runtime = preload("res://runtime.gd")

var process := {}
var buffer := PackedByteArray()
var deadline := 0

func send(command: Dictionary) -> bool:
	if process.is_empty():
		var program := Runtime.helper("export_fit")
		var args: PackedStringArray = program[1]
		args.append_array(["--strava",OS.get_user_data_dir()])
		process = OS.execute_with_pipe(program[0],args,false)
	if process.is_empty():
		return false
	var packet := (JSON.stringify(command)+"\n").to_utf8_buffer()
	if packet.size()>4096:
		return false
	process.stdio.store_buffer(packet)
	process.stdio.flush()
	deadline = Time.get_ticks_msec()+50000
	return process.stdio.get_error()==OK

func poll() -> Dictionary:
	if process.is_empty():
		return {"error":"The Strava helper is unavailable."}
	for i in 4:
		var data: PackedByteArray = process.stdio.get_buffer(4096)
		if data.is_empty():
			break
		buffer.append_array(data)
		var end := buffer.find(10)
		if end>=0:
			var response = JSON.parse_string(buffer.slice(0,end).get_string_from_utf8())
			buffer = buffer.slice(end+1)
			if response is Dictionary:
				return response
			break
	process.stderr.get_buffer(4096)
	if buffer.size()>16384 or Time.get_ticks_msec()>deadline or not OS.is_process_running(process.pid):
		stop()
		return {"error":"Strava stopped responding. Check your account before retrying."}
	return {}

func stop():
	if process.is_empty():
		return
	if OS.is_process_running(process.pid):
		process.stdio.store_buffer("{\"cmd\":\"stop\"}\n".to_utf8_buffer())
		process.stdio.flush()
		for i in 40:
			if not OS.is_process_running(process.pid):
				break
			OS.delay_msec(10)
		if OS.is_process_running(process.pid):
			OS.kill(process.pid)
	process.clear()
	buffer.clear()
