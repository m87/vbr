extends RefCounted

const INVALID := {"error": "Invalid GPX file."}
const NO_HEIGHT := {"error": "A GPX track point is missing a valid elevation."}
const MAX_BYTES := 32 * 1024 * 1024

static func number(value: String) -> float:
	value = value.strip_edges()
	return value.to_float() if value.is_valid_float() else NAN

static func distance(lat: float, lon: float, next_lat: float, next_lon: float) -> float:
	var a := sin(deg_to_rad(next_lat - lat) * 0.5)
	var b := sin(deg_to_rad(next_lon - lon) * 0.5)
	var h := a*a + cos(deg_to_rad(lat))*cos(deg_to_rad(next_lat))*b*b
	return 12742000.0 * asin(sqrt(clampf(h, 0.0, 1.0)))

static func read(path: String) -> Dictionary:
	if path.contains("://") and not path.begins_with("user://") and not path.begins_with("res://"):
		return {"error": "Choose a local GPX file."}
	if path.replace("\\", "/").begins_with("//"):
		return {"error": "Choose a local GPX file."}
	var file := FileAccess.open(path, FileAccess.READ)
	if file == null:
		return {"error": "Could not open the GPX file."}
	var size := file.get_length()
	if size > MAX_BYTES:
		return {"error": "The GPX file exceeds the 32 MiB limit."}
	var data := file.get_buffer(size)
	if data.size() != size or data.has(0):
		return INVALID
	var source := data.get_string_from_utf8()
	if source.contains("<!DOCTYPE") or source.contains("<!ENTITY"):
		return INVALID
	var xml := XMLParser.new()
	if xml.open_buffer(data) != OK:
		return INVALID
	var names: Array[String] = []
	var roles: Array[String] = []
	var points := []
	var previous_lat := NAN
	var previous_lon := NAN
	var lat := NAN
	var lon := NAN
	var elevation := ""
	var elevation_offset := 0.0
	var total := 0.0
	var root_seen := false
	var result := xml.read()
	while result == OK:
		var kind := xml.get_node_type()
		if kind == XMLParser.NODE_ELEMENT:
			var tag := xml.get_node_name()
			var local := tag.get_slice(":", tag.count(":"))
			var role := ""
			if names.is_empty():
				if root_seen or local != "gpx":
					return INVALID
				root_seen = true
				role = "gpx"
			else:
				var parent := roles.back() as String
				if (parent == "gpx" and local == "trk") or (parent == "trk" and local == "trkseg") or (parent == "trkseg" and local == "trkpt") or (parent == "trkpt" and local == "ele"):
					role = local
				if parent == "ele" or names.size() > 128:
					return INVALID
			names.append(tag)
			roles.append(role)
			if role == "trkseg":
				previous_lat = NAN
			if role == "trkpt":
				lat = number(xml.get_named_attribute_value_safe("lat"))
				lon = number(xml.get_named_attribute_value_safe("lon"))
				if not is_finite(lat) or not is_finite(lon) or absf(lat) > 90 or absf(lon) > 180:
					return {"error": "A GPX track point has invalid coordinates."}
				elevation = ""
		if kind in [XMLParser.NODE_TEXT, XMLParser.NODE_CDATA]:
			if not roles.is_empty() and roles.back() == "ele":
				elevation += xml.get_node_data()
			elif names.is_empty() and not xml.get_node_data().strip_edges().is_empty():
				return INVALID
		if kind == XMLParser.NODE_ELEMENT_END or (kind == XMLParser.NODE_ELEMENT and xml.is_empty()):
			if names.is_empty() or names.pop_back() != xml.get_node_name():
				return INVALID
			if roles.pop_back() == "trkpt":
				var height := number(elevation)
				if not is_finite(height):
					return NO_HEIGHT
				if is_nan(previous_lat):
					elevation_offset = points.back()[1] - height if not points.is_empty() else 0.0
					if points.is_empty():
						points.append([0.0, height])
				else:
					var delta := distance(previous_lat, previous_lon, lat, lon)
					if delta > 0.000001:
						total += delta
						points.append([total, height + elevation_offset])
				previous_lat = lat
				previous_lon = lon
		result = xml.read()
	if result != ERR_FILE_EOF or not names.is_empty() or not root_seen:
		return INVALID
	if points.size() < 2:
		return {"error": "The GPX track has no segments with a nonzero length."}
	return {"points": points}
