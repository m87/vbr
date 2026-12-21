extends SceneTree

const Gpx := preload("res://gpx.gd")
const PATH := "user://profile-test.gpx"

var failures := 0

func check(ok: bool, label: String):
	if not ok:
		printerr(label)
		failures += 1

func write_file(xml: String):
	var file := FileAccess.open(PATH, FileAccess.WRITE)
	file.store_string(xml)

func _initialize():
	run.call_deferred()

func run():
	var source := """<g:gpx xmlns:g="http://www.topografix.com/GPX/1/1"><g:trk>
	<g:trkseg><g:trkpt lat="0" lon="0"><g:ele>120</g:ele><time>2000</time></g:trkpt>
	<g:trkpt lat="0" lon="0"><g:ele>999</g:ele></g:trkpt>
	<g:trkpt lat="0" lon=".001"><g:ele>121</g:ele></g:trkpt></g:trkseg>
	<g:trkseg><g:trkpt lat="60" lon="10"><g:ele>500</g:ele></g:trkpt>
	<g:trkpt lat="60" lon="10.001"><g:ele>507</g:ele></g:trkpt></g:trkseg>
	</g:trk></g:gpx>"""
	write_file(source)
	var points: Array = Gpx.read(PATH).get("points", [])
	check(points.size() == 3, "Point count after joining segments")
	if points.size() == 3:
		check(points[0] == [0.0,120.0] and points[1][1] == 121 and points[2][1] == 128, "Relative elevation")
		check(absf(points[1][0]-111.195)<0.01 and absf(points[2][0]-166.792)<0.01, "Segment distance")
	var app = load("res://main.tscn").instantiate()
	app.automatic = false
	root.add_child(app)
	app.import_gpx(PATH)
	var imported = app.route
	check(imported.imported and absf(imported.length-166.792)<0.01, "Load route in the window")
	for invalid in [source.replace("<g:ele>121</g:ele>", "<extensions><g:ele>5</g:ele></extensions>"), source.replace("lat=\"60\"", "lat=\"91\""), source.trim_suffix("</g:gpx>"), "<!DOCTYPE gpx>"+source, "<gpx/>"]:
		write_file(invalid)
		check(Gpx.read(PATH).has("error"), "Reject invalid file")
		app.import_gpx(PATH)
		check(app.route == imported and not app.notice.is_empty(), "Keep route after failed import")
	DirAccess.remove_absolute(ProjectSettings.globalize_path(PATH))
	quit(failures)
