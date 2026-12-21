extends SceneTree

var radio = preload("res://bluetooth.gd").new()

func _initialize():
	call_deferred("run")

func spin():
	await create_timer(0.03).timeout
	radio.poll()

func run():
	if OS.get_environment("VBR_TEST_DIRETO") != "1":
		quit()
		return
	radio.begin()
	var deadline := Time.get_ticks_msec()+12000
	while radio.scanning and Time.get_ticks_msec()<deadline:
		await spin()
	var targets = radio.devices.filter(func(d): return d.name == "DIRETO XR")
	if targets.size() != 1:
		print("DIRETO XR device count  ", targets.size(), ". ",radio.message)
		radio.stop()
		quit(1)
		return
	radio.select("trainer",targets[0].id)
	deadline = Time.get_ticks_msec()+25000
	while not radio.readings().has("power_w") and Time.get_ticks_msec()<deadline:
		await spin()
	var success = radio.trainer.state == "Connected" and radio.readings().has("power_w")
	print(radio.trainer.state," ",radio.message," ",radio.readings().get("power_source",""))
	var pid: int = radio.child.pid
	radio.disconnect_all()
	deadline = Time.get_ticks_msec()+8000
	while radio.message != "Device disconnected." and Time.get_ticks_msec()<deadline:
		await spin()
	success = success and radio.message == "Device disconnected."
	radio.stop()
	quit(0 if success and not DirAccess.dir_exists_absolute("/proc/%d" % pid) else 1)
