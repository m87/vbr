extends SceneTree

var pack := PCKPacker.new()
var failed := false

func collect(folder: String):
	var directory := DirAccess.open(folder)
	for file in directory.get_files():
		if file.begins_with(".") or directory.is_link(file):
			continue
		var path := folder.path_join(file)
		var asset := folder=="res://art" and file.get_extension() in ["png","ttf","svg"]
		if asset or path in ["res://project.godot","res://art/OFL.txt"] or file.get_extension() in ["gd","tscn"]:
			if pack.add_file(path,path)!=OK:
				printerr(path)
				failed = true
	for item in directory.get_directories():
		if not item.begins_with(".") and not directory.is_link(item):
			collect(folder.path_join(item))

func _initialize():
	var target := OS.get_cmdline_user_args()[0]
	if OS.get_cmdline_user_args().size()>1:
		var output := FileAccess.open(OS.get_cmdline_user_args()[1],FileAccess.WRITE)
		if not output:
			quit(1)
			return
		output.store_line(Engine.get_license_text())
		output.store_line(JSON.stringify(Engine.get_copyright_info(),"  "))
		for key in Engine.get_license_info():
			output.store_line(key)
			output.store_line(Engine.get_license_info()[key])
		output.close()
	if OS.get_cmdline_user_args().size()>2:
		var folder := OS.get_cmdline_user_args()[2]
		var svg := FileAccess.get_file_as_string("res://art/icon.svg")
		for size in [16,32,48,64,128,256,512,1024]:
			var icon := Image.new()
			if icon.load_svg_from_string(svg,size/128.0)!=OK or icon.save_png(folder.path_join("%d.png" % size))!=OK:
				quit(1)
				return
	if pack.pck_start(target)!=OK:
		quit(1)
		return
	collect("res://")
	if pack.add_file("res://.godot/global_script_class_cache.cfg","res://../tools/classes.cfg")!=OK:
		failed = true
	quit(1 if failed or pack.flush()!=OK else 0)
