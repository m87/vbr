extends SceneTree

func _initialize():
	run.call_deferred()

func run():
	Engine.max_fps = 0
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	root.size = Vector2i(1920,1080)
	root.content_scale_mode = Window.CONTENT_SCALE_MODE_VIEWPORT
	root.content_scale_size = Vector2i(1920,1080)
	root.content_scale_aspect = Window.CONTENT_SCALE_ASPECT_KEEP
	var app = load("res://main.tscn").instantiate()
	root.add_child(app)
	for child in app.get_children():
		if child is CanvasLayer:
			child.scale = Vector2(1.5,1.5)
	app.act("demo")
	app.act("view0")
	app.act("start")
	app.advance(50)
	var lines := PackedStringArray(["Godot " + Engine.get_version_info().string, OS.get_processor_name(), RenderingServer.get_video_adapter_name(), "OpenGL Compatibility, full detail, MSAA 3D %s, FOV %s°, 3D scale %.2f" % [root.msaa_3d,app.fov,root.scaling_3d_scale]])
	for view in ["Side view","Rider view"]:
		await create_timer(2).timeout
		await RenderingServer.frame_post_draw
		var size := root.get_texture().get_image().get_size()
		if size != Vector2i(1920,1080) or DisplayServer.window_get_vsync_mode() != DisplayServer.VSYNC_DISABLED:
			printerr("Invalid benchmark settings  ",size, " vsync ",DisplayServer.window_get_vsync_mode())
			quit(1)
			return
		var start := Time.get_ticks_usec()
		var frames := 0
		while Time.get_ticks_usec()-start < 10000000:
			await RenderingServer.frame_post_draw
			frames += 1
		var seconds := (Time.get_ticks_usec()-start)/1000000.0
		lines.append("%s  %d frames / %.3f s = %.1f FPS" % [view, frames, seconds, frames/seconds])
		app.act("view")
	lines.append("Window %s. The 1920×1080 buffer was scaled to the window. MSAA setting 1 means 2×." % root.size)
	lines.append("1920×1080, VSync off, uncapped. A monotonic clock measured the average after each view warmed up.")
	print("\n".join(lines))
	quit()
