extends SceneTree

class Radio extends "res://bluetooth.gd":
	var launches := 0
	var commands: Array = []

	func launch() -> bool:
		if child.is_empty():
			launches += 1
			var python: String = preload("res://runtime.gd").helper("ble")[0]
			var script := "import sys; sys.stdin.readline()" if launches==1 else "import sys; next((line for line in sys.stdin if 'stop' in line),None)"
			child = OS.execute_with_pipe(python,["-c",script],false)
		return not child.is_empty()

	func send(command: Dictionary):
		commands.append(command)
		super(command)

var errors := 0

func check(ok: bool, label: String):
	if not ok:
		push_error(label)
		errors += 1

func _initialize():
	call_deferred("run")

func run():
	var radio := Radio.new()
	radio.launch()
	radio.hr.reset("strap")
	radio.hr.retry_after = Time.get_ticks_msec()+15000
	radio.select("trainer","selected")
	var deadline := Time.get_ticks_msec()+3000
	while not radio.child.is_empty() and Time.get_ticks_msec()<deadline:
		await create_timer(0.02).timeout
		radio.poll()
	check(radio.child.is_empty() and radio.trainer.id=="selected" and radio.hr.id=="strap","Selection survives a crash")
	radio.recover()
	radio.recover("hr")
	check(radio.launches==1,"Throttle retries after a crash")
	radio.trainer.retry_after = 0
	radio.recover()
	radio.recover()
	check(radio.launches==2 and radio.commands.size()==2,"One retry after a crash")
	check(radio.commands.back().id=="selected","Device ID after a crash")
	radio.accept({"type":"sample","source":"FTMS","power_w":0},Time.get_ticks_msec()-5000)
	radio.recover()
	check(radio.commands.size()==3,"Retry after power data expires")
	var trainer_seq := radio.trainer.seq
	radio.hr.retry_after = 0
	radio.recover("hr")
	radio.recover("hr")
	check(radio.commands.size()==4 and radio.commands.back().id=="strap" and radio.commands.back().role=="hr","Retry the strap only")
	check(radio.trainer.seq==trainer_seq and radio.launches==2,"One process with independent connections")
	radio.hr.retry_after = 0
	radio.recover("hr")
	check(radio.commands.size()==4,"Do not interrupt slow service discovery")
	var now := Time.get_ticks_msec()
	radio.accept({"type":"state","role":"hr","state":"Connected"},now-12000)
	radio.accept({"type":"sample","source":"HR","heart_rate_bpm":124},now-11000)
	radio.recover("hr")
	check(radio.commands.size()==4 and not radio.readings().has("heart_rate_bpm"),"A stale reading must not disconnect the strap")
	radio.accept({"type":"sample","source":"HR","heart_rate_bpm":null},now)
	radio.recover("hr")
	check(radio.hr.no_contact and radio.commands.size()==4,"Keep the connection on loss of contact")
	radio.accept({"type":"sample","source":"HR","heart_rate_bpm":125},now)
	check(not radio.hr.no_contact and radio.readings().heart_rate_bpm==125,"Recover on the same connection")
	radio.accept({"type":"state","role":"hr","state":"Disconnected","message":"Lost"},now)
	radio.recover("hr")
	check(radio.commands.size()==4 and not radio.readings().has("heart_rate_bpm"),"Allow time to disconnect")
	radio.hr.retry_after = 0
	radio.recover("hr")
	check(radio.commands.size()==5 and radio.commands.back().id=="strap","Reconnect on a confirmed disconnect")
	radio.disconnect_role("hr")
	radio.hr.retry_after = 0
	radio.recover("hr")
	check(radio.commands.size()==6 and not radio.hr.id and radio.trainer.id=="selected","Stop strap retries")
	radio.disconnect_all()
	radio.trainer.retry_after = 0
	radio.recover()
	check(radio.commands.size()==7 and radio.trainer.id.is_empty(),"Manual disconnect")
	radio.select("trainer","selected")
	radio.stop()
	radio.trainer.retry_after = 0
	radio.recover()
	check(radio.child.is_empty() and radio.launches==2 and radio.trainer.id.is_empty(),"Shutdown")
	quit(errors)
