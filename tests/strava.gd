extends SceneTree

class SimulatedClient extends "res://strava.gd":
	var requests := []
	var reply := {}

	func send(command: Dictionary) -> bool:
		requests.append(command)
		match command.cmd:
			"open": reply = {"screen":"setup"}
			"begin": reply = {"screen":"authorize","url":"https://www.strava.com/oauth/authorize?example"}
			"authorize": reply = {"screen":"ready","remembered":command.remember}
			"upload": reply = {"screen":"pending","id":"1234"}
			"status": reply = {"screen":"done","message":"Strava processed your ride.","activity_id":"9007199254740993"}
		return true

	func poll() -> Dictionary:
		var result := reply
		reply = {}
		return result

var failures := 0

func check(ok: bool, message: String):
	if not ok:
		push_error(message)
		failures += 1

func press(panel, label: String):
	for node in panel.get_children():
		if node is Button and node.text.begins_with(label):
			check(not node.disabled,"Disabled button "+label)
			node.pressed.emit()
			panel._process(0.0)
			return
	check(false,"Missing button "+label)

func _initialize():
	run.call_deferred()

func run():
	var panel = preload("res://ui/strava_panel.gd").new()
	var mock := SimulatedClient.new()
	panel.client = mock
	root.add_child(panel)
	panel.open("example.jsonl",false)
	panel._process(0.0)
	panel.edits.client.text = "1234"
	press(panel,"Copy authorization")
	check(panel.screen=="authorize","Manual authorization")
	check(panel.edits.secret.secret and panel.edits.redirect.secret,"Masked credentials")
	panel.edits.secret.text = "test"
	panel.edits.redirect.text = "test"
	var persistent := OS.get_name()=="Linux"
	if persistent:
		press(panel,"Remember")
	press(panel,"Connect to Strava")
	check(panel.screen=="ready" and panel.remembered==persistent,"Review before sending")
	check(mock.requests.size()==3 and panel.edits.is_empty(),"Connecting does not upload")
	press(panel,"Upload now")
	check(panel.screen=="pending" and panel.next_check>Time.get_ticks_msec(),"Wait for processing")
	check(mock.requests.back()=={"cmd":"upload","ride":"example.jsonl","include_hr":false},"Respect privacy choice")
	panel.next_check = 1
	panel._process(0.0)
	panel._process(0.0)
	check(mock.requests.back().cmd=="status" and panel.screen=="done","Confirm processing")
	check(panel.activity_url=="https://www.strava.com/activities/9007199254740993","Use the exact activity ID, not the upload ID")
	var count: int = mock.requests.size()
	press(panel,"Copy activity link")
	check(panel.message.contains("copied") and mock.requests.size()==count,"Local link without another request")
	panel.handle({"screen":"done","message":"Already uploaded.","activity_id":"12/other"})
	check(panel.activity_url.is_empty(),"No untrusted links")
	panel.handle({"screen":"done","message":"Already uploaded."})
	check(panel.activity_url.is_empty(),"No invented link if the service omitted the ID")
	press(panel,"Back to summary")
	check(not panel.visible and not panel.is_processing(),"Stop polling when closed")
	quit(failures)
