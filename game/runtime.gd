extends RefCounted

static func protect_file(path: String) -> bool:
	if OS.get_name()=="Windows":
		return true
	return FileAccess.set_unix_permissions(path,FileAccess.UNIX_READ_OWNER | FileAccess.UNIX_WRITE_OWNER)==OK

static func helper(name: String) -> Array:
	var windows := OS.get_name()=="Windows"
	var args := PackedStringArray()
	if OS.has_feature("editor"):
		var root := ProjectSettings.globalize_path("res://").path_join("..").simplify_path()
		var python := OS.get_environment("VBR_PYTHON")
		if python.is_empty():
			python = root.path_join(".venv/Scripts/python.exe" if windows else ".venv/bin/python")
		args.append(root.path_join("helpers/"+name+".py"))
		return [python,args]
	var base := OS.get_executable_path().get_base_dir()
	if OS.get_name()=="macOS":
		base = base.get_base_dir().path_join("Resources/helpers")
	var executable := name+".exe" if windows else name
	return [base.path_join(name).path_join(executable),args]
