extends Node3D

const PERIOD = 360
const BLOCK = 90
const EYE = 1.62
const LANES = [-54,-12,-4.5,-3.22,-2.97,-2.85,2.85,2.97,3.22,4.5,12,54]
const COLORS = ["719653","8da952","cfbb81","626965","ebe6ca","626965","ebe6ca","626965","cfbb81","8da952","719653"]
var camera := Camera3D.new()
var backdrop := Sprite3D.new()
var route
var low := false
var blocks := {}
var path := PackedVector2Array([Vector2.ZERO])
var material := StandardMaterial3D.new()
var triangles := PackedVector3Array()
var colors := PackedColorArray()
var rng := RandomNumberGenerator.new()

func _ready():
	material.vertex_color_use_as_albedo = true
	material.vertex_color_is_srgb = true
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	for i in PERIOD:
		var t := TAU*(i+0.5)/PERIOD
		var heading := 0.3*sin(t)+0.13*sin(2*t)
		path.append(path[i]+Vector2(sin(heading),-cos(heading)))
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color("7ea398")
	env.fog_enabled = true
	env.fog_mode = Environment.FOG_MODE_DEPTH
	env.fog_light_color = Color("7ea398")
	env.fog_depth_begin = 20
	env.fog_depth_curve = 1.1
	env.fog_density = 1.0
	camera.environment = env
	camera.keep_aspect = Camera3D.KEEP_WIDTH
	camera.near = 0.1
	add_child(camera)
	camera.add_child(backdrop)
	backdrop.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	backdrop.position.z = -350
	var mat := StandardMaterial3D.new()
	mat.disable_fog = true
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	backdrop.material_override = mat

func center(s: float) -> Vector3:
	var h: float = route.height(s)
	if route.reference:
		return Vector3(0,h,-s)
	var local := fposmod(s,PERIOD)
	var i := floori(local)
	var p := path[i].lerp(path[i+1],local-i)+path[PERIOD]*floorf(s/PERIOD)
	return Vector3(p.x,h,p.y)

func right_at(s: float) -> Vector3:
	var direction := center(s+1)-center(s-1)
	return Vector3(-direction.z,0,direction.x).normalized()

func show_frame(profile, s: float, fov: float, simple: bool):
	if route != profile or low != simple:
		for item in blocks.values():
			item.queue_free()
		blocks.clear()
		route = profile
		low = simple
		camera.far = 410
		camera.environment.fog_depth_end = 145 if low else 270
		get_viewport().msaa_3d = Viewport.MSAA_DISABLED if low else Viewport.MSAA_2X
	camera.fov = fov
	backdrop.material_override.albedo_texture = backdrop.texture
	backdrop.pixel_size = 701*tan(deg_to_rad(fov/2))/2560
	var first := floori(s/BLOCK)-1
	var last := first+(3 if low else 5)
	for key in blocks.keys():
		if key < first or key > last:
			blocks[key].queue_free()
			blocks.erase(key)
	for i in range(first,last+1):
		if not blocks.has(i):
			blocks[i] = build(i)
	var forward := center(s+14)-center(s)
	forward.y = 0
	camera.position = center(s)+EYE*Vector3.UP+right_at(s)*1.05
	camera.look_at(camera.position+forward,Vector3.UP)

func triangle(a: Vector3,b: Vector3,c: Vector3,color: Color):
	triangles.append(a)
	triangles.append(b)
	triangles.append(c)
	colors.append(color)
	colors.append(color)
	colors.append(color)

func quad(a: Vector3,b: Vector3,c: Vector3,d: Vector3,color: Color):
	triangle(a,b,c,color)
	triangle(a,c,d,color)

func strip(s: float) -> PackedVector3Array:
	var pts := PackedVector3Array()
	var centerline := center(s)
	var right := right_at(s)
	for x in LANES:
		var bank := maxf(0,absf(x)-6)*(.09+0.079*sin(.06*s+signf(x)*3.8))
		pts.append(centerline+right*x+Vector3.UP*bank)
	return pts

func pine(base: Vector3, height: float):
	var shade := rng.randf_range(0.85,1.14)
	var points := 4 if low else 6
	var width := height*rng.randf_range(0.135,0.205)
	var start := rng.randf_range(-1,1)
	var trunk := Vector3.RIGHT*height*0.024
	var top := Vector3.UP*height*0.5
	quad(base-trunk,base+trunk,base+trunk+top,base-trunk+top,Color("584533"))
	for k in (2 if low else 3):
		var r := width*(1-0.18*k)
		var y := height*(0.14+0.184*k)
		var peak := base+Vector3.UP*height*((0.72+0.28*k) if low else (0.62+0.19*k))
		for j in points:
			var a := start+TAU*j/points
			var b := start+TAU*(j+1)/points
			var c := Color("123f3b").lerp(Color("53834b"),0.5+0.48*cos(a))
			c = Color(c.r*shade,c.g*shade,c.b*shade)
			triangle(peak,base+Vector3(cos(a)*r,y,sin(a)*r),base+Vector3(cos(b)*r,y,sin(b)*r),c)

func post(base: Vector3, right: Vector3):
	var w := right*0.065
	for span in [[0,0.50,"f0edd6"],[0.50,0.71,"243938"],[0.71,0.8,"f1ebc5"]]:
		var a: Vector3 = base+Vector3.UP*span[0]
		var b: Vector3 = base+Vector3.UP*span[1]
		quad(a-w,a+w,b+w,b-w,Color(span[2]))

func build(block: int) -> MeshInstance3D:
	triangles.clear()
	colors.clear()
	rng.seed = 713+block
	var begin := block*BLOCK
	var a := strip(begin)
	var step := 2 if low else 1
	for s in range(begin,begin+BLOCK,step):
		var b := strip(s+step)
		for i in LANES.size()-1:
			var tint := Color(COLORS[i])
			if i in [0,1,9,10]:
				tint = tint.lerp(Color("adc069"),0.3+0.22*sin(0.14*s+i))
			quad(a[i],a[i+1],b[i+1],b[i],tint)
		var p := center(s)
		var r := right_at(s)
		if posmod(s,10)<4:
			var q := center(s+step)
			var n := right_at(s+step)
			var lift := Vector3.UP*0.009
			quad(p-r*.054+lift,p+r*.054+lift,q+n*.054+lift,q-n*.054+lift,Color("eee3ba"))
		for sign_x in [-1,1]:
			if s%20 == 0:
				post(p+r*sign_x*3.93,r)
			if s%4==0 and rng.randf()>0.21:
				for layer in (1 if low else 3):
					var x := rng.randf_range(5.3,9.5)+layer*5.7
					pine(p+r*(sign_x*x)-Vector3.UP*0.25,rng.randf_range(3.2,9.5)+layer)
		a = b
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = triangles
	arrays[Mesh.ARRAY_COLOR] = colors
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,arrays)
	var instance := MeshInstance3D.new()
	instance.mesh = mesh
	instance.material_override = material
	instance.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(instance)
	return instance
