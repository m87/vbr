extends SceneTree

func _initialize():
	run.call_deferred()

func run():
	var app = load("res://main.tscn").instantiate()
	root.add_child(app)
	for frame in range(975):
		match frame:
			46: app.act("ftp")
			62,67,72:
				var key := InputEventKey.new()
				key.unicode = 48 if frame==72 else 50
				key.pressed = true
				app._input(key)
			98: app.act("save_ftp")
			110: app.act("demo")
			153: app.act("ftp_test")
			206: app.act("mode:training")
			256: app.act("edit")
			283:
				app.act("block_next")
				app.act("level_more")
			313: app.act("back")
			345: app.act("mode:gpx")
			398:
				app.act("mode:freeride")
				app.act("plan:1")
				app.act("length_less")
			437: app.act("plan:2")
			485:
				app.act("start")
				app.advance(88)
			642: app.act("view")
			800: app.act("view")
			860: app.act("pause")
			912: app.act("finish")
		await process_frame
	quit()
