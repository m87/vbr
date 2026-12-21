extends Node2D

const Cyclist = preload("res://world/cyclist.gd")
const LENGTH = 126.0
const SCALE = 1020.0/LENGTH
var rider := Cyclist.new()
var route
var start := -1.0
var origin := 0.0
var vertical := 1.0
var low := false

func _ready():
	add_child(rider)

func show_frame(profile, state: Dictionary, simple: bool):
	var s: float = state.distance
	var first := floorf(minf(s,profile.length-0.00001)/LENGTH)*LENGTH
	if first != start or profile != route or simple != low:
		route = profile
		start = first
		low = simple
		origin = route.height(start+LENGTH*0.5)
		var rise := 0.1
		for i in 158:
			rise = maxf(rise,absf(route.height(start+i-16)-origin))
		vertical = minf(2.25*SCALE,85/rise)
		queue_redraw()
	var x := 130+(s-start)*SCALE
	rider.set_pose(Vector2(x,level(x)),-atan(profile.slope(s)*vertical/SCALE),s,state.cranks)

func level(x: float) -> float:
	return 451-(route.height(start+(x-130)/SCALE)-origin)*vertical

func pine(x: float, y: float, h: float):
	draw_line(Vector2(x,y),Vector2(x,y-h*0.5),Color("493c26"),h*0.038)
	for i in 3:
		var r := h*0.18*(1-i*0.21)
		var b := y-h*(0.13+i*0.183)
		var peak := Vector2(x,y-h*(0.7+i*0.15))
		draw_colored_polygon([Vector2(x-r,b),peak,Vector2(x+r,b),Vector2(x,b+h*0.036)],Color("164a3e"))
		draw_colored_polygon([peak,Vector2(x+r,b),Vector2(x,b-h*0.04)],Color("36693e"))
		draw_colored_polygon([peak,Vector2(x,b-h*0.04),Vector2(x-r*0.44,b)],Color("235947"))

func _draw():
	if not route:
		return
	var rng := RandomNumberGenerator.new()
	rng.seed = 94
	for i in (7 if low else 14):
		var x := (i*(190 if low else 96))+rng.randf_range(0,64)
		pine(x,level(x)+12,rng.randf_range(72,194))
	var road := PackedVector2Array()
	for i in 321:
		road.append(Vector2(i*4,level(i*4)))
	var grass := road.duplicate()
	grass.append(Vector2(1280,720))
	grass.append(Vector2(0,720))
	draw_colored_polygon(grass,Color("adba54"))
	for x in range(0,1280,80):
		draw_colored_polygon([Vector2(x,level(x)+50),Vector2(x+81,level(x+80)+55),
			Vector2(x+125,720),Vector2(x-57,720)], Color("669149") if x%160 else Color("7b9f4b"))
	for i in (30 if low else 108):
		var x := rng.randf()*1280
		var y := level(x)+rng.randf_range(31,83)
		var r := rng.randf()*25
		draw_colored_polygon([Vector2(x,y),Vector2(x+r,y-3),Vector2(x+r+11,y+2)],Color("7c9b43") if i%2 else Color("eee07a"))
	draw_polyline(road,Color("e8d59a"),45,true)
	draw_polyline(road,Color("47565c"),33,true)
	draw_polyline(road,Color("637070"),29,true)
	for offset in [-12,12]:
		draw_set_transform(Vector2(0,offset))
		draw_polyline(road,Color("f4e3b2"),1.4,true)
	draw_set_transform(Vector2.ZERO)
	for x in range(42,1280,170):
		var y := level(x)-17
		draw_rect(Rect2(x,y-20,6,20),Color("f6efd4"))
		draw_rect(Rect2(x,y-17,6,6),Color("283d3e"))
	if not route.repeating and route.length-start <= LENGTH:
		var x: float = 130+(route.length-start)*SCALE
		var y := level(x)
		draw_line(Vector2(x,y-18),Vector2(x,y-87),Color("f8f3da"),3)
		for i in 4:
			for j in 3:
				draw_rect(Rect2(x+i*8,y-87+j*8,8,8),Color.BLACK if (i+j)%2 else Color.WHITE)
