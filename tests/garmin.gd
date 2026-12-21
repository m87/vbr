extends SceneTree

var radio := preload("res://bluetooth.gd").new()

func _initialize():
	run.call_deferred()

func tick():
	await create_timer(0.05).timeout
	radio.poll()
	radio.recover("hr")
	radio.recover("trainer")

func run():
	if OS.get_environment("VBR_TEST_GARMIN")!="1":
		quit()
		return
	radio.begin()
	var deadline := Time.get_ticks_msec()+12000
	while radio.scanning and Time.get_ticks_msec()<deadline:
		await tick()
	var straps := radio.candidates("hr").filter(func(d): return d.name.begins_with("HRM-Dual"))
	var bikes := radio.candidates("trainer").filter(func(d): return d.name=="DIRETO XR")
	if straps.size()!=1:
		printerr("Expected one HRM-Dual. ",radio.message)
		radio.stop()
		quit(1)
		return
	radio.select("hr",straps[0].id)
	var start := Time.get_ticks_msec()
	var first := -1
	var last := -1
	var count := 0
	var max_gap := 0
	var next_print := start+10000
	var previous := ""
	var initial_seq := -1
	var has_power := false
	while Time.get_ticks_msec()-start < 120000 or first>=0:
		await tick()
		var now := Time.get_ticks_msec()
		if radio.hr.state!=previous:
			print((now-start)/1000.0," s  HRM-Dual  ",radio.hr.state)
			previous = radio.hr.state
		has_power = has_power or radio.readings().has("power_w")
		var sample: Array = radio.hr.samples.get("HR",{}).get("heart_rate_bpm",[])
		if sample and last!=sample[1]:
			if first<0:
				first = now
				initial_seq = radio.hr.seq
				if bikes.size()==1:
					radio.select("trainer",bikes[0].id)
			last = sample[1]
			count += 1
		if last>=0:
			max_gap = maxi(max_gap,now-last)
		if now>=next_print:
			print("Readings ",count,"  Max gap ",max_gap," ms  Attempts ",radio.hr.seq,"  Trainer data ",has_power)
			next_print += 10000
		if first>=0 and now-first>=90000:
			break
	var stable := first>=0 and Time.get_ticks_msec()-first>=90000 and initial_seq==radio.hr.seq and radio.hr.state=="Connected"
	print("Stable for 90 seconds ",stable,"  Readings ",count,"  Max gap ",max_gap," ms  Trainer data ",has_power)
	radio.stop()
	quit(0 if stable and count>1 else 1)
