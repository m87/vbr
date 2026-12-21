extends RefCounted

const EXPIRY_MS := 5000
const STRAP_EXPIRY_MS := 10000
const RETRY_MS := 15000
const RECONNECT_MS := 2000
const Resistance = preload("res://resistance.gd")
var resistance := Resistance.new()

class Link:
	var role: String
	var id := ""
	var state := "Disconnected"
	var seq := 0
	var retry_after := 0
	var no_contact := false
	var samples := {}

	func _init(kind: String):
		role = kind

	func reset(next_id := ""):
		id = next_id
		seq += 1
		state = "Connecting…" if id else "Disconnected"
		no_contact = false
		samples.clear()

	func update(event: Dictionary, now: int):
		var source: String = event.source
		if role=="hr" and source!="HR" or role=="trainer" and source not in ["FTMS","Cycling Power"]:
			return
		if not samples.has(source):
			samples[source] = {}
		for field in ["power_w","cadence_rpm","heart_rate_bpm"]:
			if not event.has(field) or (role=="hr" and field!="heart_rate_bpm"):
				continue
			var value = event[field]
			if value==null or (field=="heart_rate_bpm" and value<=0):
				samples[source].erase(field)
			else:
				samples[source][field] = [value,now]
			if role=="hr":
				no_contact = value==null or value<=0
			elif field=="power_w":
				retry_after = now+EXPIRY_MS

	func append_fresh(result: Dictionary, now: int):
		var sources := ["HR"] if role=="hr" else ["FTMS","Cycling Power"]
		var expiry := STRAP_EXPIRY_MS if role=="hr" else EXPIRY_MS
		for source in sources:
			if not samples.has(source):
				continue
			for field in samples[source]:
				var entry: Array = samples[source][field]
				if not result.has(field) and now-entry[1]<expiry:
					result[field] = entry[0]
					result[field.rsplit("_",true,1)[0]+"_source"] = source

var devices: Array = []
var trainer := Link.new("trainer")
var hr := Link.new("hr")
var links := {"trainer":trainer,"hr":hr}
var message := ""
var scanning := false
var child := {}
var pending := PackedByteArray()

func begin():
	scan()

func launch() -> bool:
	if not child.is_empty():
		return true
	var program := preload("res://runtime.gd").helper("ble")
	child = OS.execute_with_pipe(program[0],program[1],false)
	if child.is_empty():
		message = "Could not start Bluetooth. Try again or use the demo."
	return not child.is_empty()

func send(command: Dictionary):
	if not child.is_empty():
		child.stdio.store_buffer((JSON.stringify(command)+"\n").to_utf8_buffer())
		child.stdio.flush()

func scan():
	if scanning or not launch():
		return
	devices = devices.filter(func(d): return d.id==trainer.id or d.id==hr.id)
	scanning = true
	message = ""
	send({"cmd":"scan"})

func candidates(role: String) -> Array:
	var other := hr if role=="trainer" else trainer
	return devices.filter(func(d): return role in d.roles and d.id!=other.id)

func select(role: String, id: String):
	if role not in links or id.is_empty():
		return
	var other := hr if role=="trainer" else trainer
	if id==other.id or not launch():
		return
	var link: Link = links[role]
	if role=="trainer":
		release_control()
		if id==link.id:
			resistance.connection_lost()
		else:
			resistance = Resistance.new()
	link.reset(id)
	link.retry_after = Time.get_ticks_msec()+RETRY_MS
	message = ""
	send({"cmd":"connect","role":role,"id":id,"seq":link.seq})

func recover(role := "trainer"):
	var link: Link = links[role]
	if role=="hr" and link.state in ["Connected","Connecting…"]:
		return
	var now := Time.get_ticks_msec()
	if link.id and now>=link.retry_after:
		link.retry_after = now+RETRY_MS
		select(role,link.id)

func disconnect_role(role: String):
	var link: Link = links[role]
	if not link.id:
		return
	if role=="trainer":
		release_control()
		resistance = Resistance.new()
	link.reset()
	message = ""
	send({"cmd":"disconnect","role":role,"seq":link.seq})

func disconnect_all():
	for role in links:
		disconnect_role(role)

func release_control(disarm := true):
	var cmd := resistance.release(trainer.seq,disarm)
	if cmd:
		send(cmd)

func control_power(sample: Dictionary, watts: int, ceiling: int):
	var cmd := resistance.update(trainer.seq,Time.get_ticks_msec(),sample,watts,ceiling)
	if cmd:
		send(cmd)

func stop():
	release_control()
	trainer.reset()
	hr.reset()
	if not child.is_empty():
		send({"cmd":"stop"})
		var deadline := Time.get_ticks_msec()+6000
		while Time.get_ticks_msec()<deadline:
			if not OS.is_process_running(child.pid):
				break
			OS.delay_msec(10)
		if Time.get_ticks_msec()>=deadline and OS.is_process_running(child.pid):
			OS.kill(child.pid)
	child.clear()
	pending.clear()
	scanning = false

func poll():
	if child.is_empty():
		return
	for i in 16:
		var chunk: PackedByteArray = child.stdio.get_buffer(8192)
		if chunk.is_empty():
			break
		pending.append_array(chunk)
		var end := pending.find(10)
		while end >= 0:
			var event = JSON.parse_string(pending.slice(0,end).get_string_from_utf8())
			if event is Dictionary:
				accept(event,Time.get_ticks_msec())
			pending = pending.slice(end+1)
			end = pending.find(10)
	for i in 8:
		if child.stderr.get_buffer(8192).is_empty():
			break
	if not OS.is_process_running(child.pid):
		child.clear()
		resistance.connection_lost()
		for link in links.values():
			link.reset(link.id)
			if link.id:
				link.state = "Connection failed"
				if link.role=="hr":
					link.retry_after = Time.get_ticks_msec()+RECONNECT_MS
		scanning = false
		pending.clear()
		message = "Bluetooth stopped. Scan again or try the demo."

func accept(event: Dictionary, now: int):
	match event.get("type"):
		"device":
			for dev in devices:
				if dev.id==event.id:
					dev.merge(event,true)
					return
			devices.append(event)
			return
		"scan_done":
			scanning = false
			return
		"error":
			if not event.has("seq"):
				message = event.message
				return
	var role: String = event.get("role","hr" if event.get("source")=="HR" else "trainer")
	if role not in links:
		return
	var link: Link = links[role]
	if event.has("seq") and int(event.seq)!=link.seq:
		return
	if role=="trainer" and event.has("seq") and trainer.id:
		if event.type=="capabilities":
			resistance.capabilities(event)
			return
		if event.type=="control":
			resistance.feedback(event)
			return
		if event.type=="error" or (event.type=="state" and event.state=="Disconnected"):
			resistance.connection_lost()
	match event.get("type"):
		"state":
			link.state = event.state
			if link.state=="Disconnected":
				link.samples.clear()
				if role=="hr" and link.id:
					link.retry_after = now+RECONNECT_MS
				message = event.message
		"error":
			message = event.message
			link.state = "Connection failed"
			link.samples.clear()
		"sample":
			link.update(event,now)

func readings(now: int = -1) -> Dictionary:
	if now < 0:
		now = Time.get_ticks_msec()
	var result := {}
	hr.append_fresh(result,now)
	trainer.append_fresh(result,now)
	return result
