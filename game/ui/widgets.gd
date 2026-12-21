extends Control

const INK = Color("0b2228")
const DECK = Color("112f34")
const TILE = Color("1b3c40")
const EDGE = Color("335154")
const MUTED = Color("adc2c1")
const MILK = Color("f8f8ed")
const LIME = Color("cefb59")
const CORAL = Color("ff8b67")
const SKY = Color("71dbe6")
const CENTER = HORIZONTAL_ALIGNMENT_CENTER
const RIGHT = HORIZONTAL_ALIGNMENT_RIGHT
const VIEWS = ["Side view","Rider view","Metrics only"]
const LINES = {
	"bluetooth":[[5,6,18,17,11,22,11,2,18,7,5,18]],
	"full":[[4,9,4,4,9,4],[15,4,20,4,20,9],[4,15,4,20,9,20],[15,20,20,20,20,15]],
	"back":[[20,12,4,12,11,5],[4,12,11,19]],
	"next":[[4,12,20,12,13,5],[20,12,13,19]],
	"close":[[5,5,19,19],[19,5,5,19]],
	"hill":[[2,19,22,5,22,19,2,19]],
	"check":[[3,12,10,19,21,5]],
	"plus":[[12,4,12,20],[4,12,20,12]],
	"minus":[[4,12,20,12]],
	"road":[[3,21,9,3],[21,21,15,3],[12,20,12,15],[12,10,12,7]],
	"meter":[[4,19,4,13],[12,19,12,5],[20,19,20,9]],
	"flag":[[5,22,5,3,20,3,17,8,20,13,5,13]],
	"file":[[5,2,14,2,19,7,19,22,5,22,5,2],[14,2,14,7,19,7],[9,14,15,14],[12,11,12,17]],
	"folder":[[2,5,9,5,12,8,22,8,22,20,2,20,2,5]],
	"pause":[[8,5,8,19],[16,5,16,19]],
	"copy":[[4,14,4,3,15,3],[9,8,20,8,20,21,9,21,9,8]],
	"save":[[12,2,12,16,6,10],[12,16,18,10],[3,16,3,21,21,21,21,16]],
	"upload":[[12,16,12,2,6,8],[12,2,18,8],[3,16,3,21,21,21,21,16]],
	"eye":[[1,12,7,6,12,5,17,6,23,12,17,18,12,19,7,18,1,12]],
	"cadence":[[4,5,8,5,12,12,16,19,20,19]],
	"time":[[12,6,12,12,16,14]],
	"heart":[[12,21,3,13,2,9,3,6,6,4,9,4,12,7,15,4,18,4,21,6,22,9,21,13,12,21]],
	"gauge":[[12,14,17,9]],
	"repeat":[[19,2,19,8,13,8]],
	"route":[[8,18,15,18,9,6,16,6]],
	"side":[[5,15,10,9,16,9,12,15,8,5,6,5],[12,15,5,15],[19,15,15,5,18,5]],
	"search":[[15,15,21,21]]
}
const RINGS = {
	"side":[[5,15,4],[19,15,4]],"eye":[[12,12,3]],"time":[[12,12,9]],
	"cadence":[[12,12,6]],"route":[[5,18,3],[19,6,3]],"help":[[12,12,9.5]],"search":[[10,10,7]]
}

var app
var targets := []
var focus := -1
var pressed := ""
var mouse := Vector2(-1,-1)
var fonts := []
var profile := PackedVector2Array()
var profile_size := Vector2.ZERO
var profile_route

func _ready():
	for weight in ["Semibold","Black","BlackItalic"]:
		var font := FontFile.new()
		font.load_dynamic_font("res://art/Lato-"+weight+".ttf")
		fonts.append(font)

func mask(offsets: Array,colors: Array,vertical: bool) -> GradientTexture2D:
	var texture := GradientTexture2D.new()
	texture.gradient = Gradient.new()
	texture.gradient.offsets = PackedFloat32Array(offsets)
	texture.gradient.colors = PackedColorArray(colors)
	texture.fill_to = Vector2.DOWN if vertical else Vector2.RIGHT
	return texture

func points(coords: Array) -> PackedVector2Array:
	var pts := PackedVector2Array()
	for i in range(0,coords.size(),2):
		pts.append(Vector2(coords[i],coords[i+1]))
	return pts

func icon(id: String, x: float,y: float,sz: float, color := MILK):
	if id.is_empty():
		return
	draw_set_transform(Vector2(x,y)-Vector2.ONE*sz/2,0,Vector2.ONE*sz/24)
	for coords in LINES.get(id,[]):
		var line := points(coords)
		var width := 3.2 if id in ["pause","meter"] else 1.85
		draw_polyline(line,color,width,true)
		draw_circle(line[0],width/2,color)
		draw_circle(line[-1],width/2,color)
	for circle in RINGS.get(id,[]):
		draw_circle(Vector2(circle[0],circle[1]),circle[2],color,false,1.8,true)
	match id:
		"peaks":
			draw_colored_polygon(points([0,19,8.9,4.4,12.3,10,15.7,4.4,25,19,20.8,19,15.65,10.6,10.5,19,6.4,19,10.35,12.95,8.85,10.7,3.9,19]),color)
			draw_colored_polygon(points([13.35,19,15.65,15.2,18,19]),color)
		"play": draw_colored_polygon(points([7,3,21,12,7,21]),color)
		"bolt": draw_colored_polygon(points([13.7,1,3,14,10.2,14,9.5,23,21.3,9.3,13,9.3]),color)
		"gauge":
			draw_arc(Vector2(12,14),10,-3.56,0.42,30,color,1.9,true)
			draw_circle(Vector2(12,14),2,color)
		"repeat": draw_arc(Vector2(12,12),8,-0.6,-5.64,32,color,2,true)
		"help":
			draw_arc(Vector2(12,9.6),3,-3,1.57,25,color,2,true)
			draw_line(Vector2(12,12),Vector2(12,14),color,2)
			draw_circle(Vector2(12,17),1.25,color,true,-1,true)
	draw_set_transform(Vector2.ZERO)

func panel(rect: Rect2, fill: Color, radius := 14, border := Color.TRANSPARENT):
	var style := StyleBoxFlat.new()
	style.bg_color = fill
	style.set_corner_radius_all(radius)
	if border.a:
		style.border_color = border
		style.set_border_width_all(1)
	draw_style_box(style,rect)

func label(x: float, y: float, text: String, sz := 18, color := MILK, bold := 0, width := 500.0, align := HORIZONTAL_ALIGNMENT_LEFT):
	var font: FontFile = fonts[bold]
	var baseline := y + (font.get_ascent(sz)-font.get_descent(sz))/2
	if text.length()>15 and font.get_string_size(text,HORIZONTAL_ALIGNMENT_LEFT,-1,sz).x>width:
		while text and font.get_string_size(text+"…",HORIZONTAL_ALIGNMENT_LEFT,-1,sz).x>width:
			text = text.left(-1)
		text += "…"
	draw_string(font,Vector2(x,roundf(baseline)),text,align,width,sz,color)

func button(r: Rect2,id: String,text: String,symbol := "",style := "",sz := 17,arrow := false):
	var fg := MILK
	var fill := TILE
	var border := EDGE
	match style:
		"primary":
			fill = LIME
			fg = INK
			border = Color.TRANSPARENT
		"selected":
			fill = Color("284538")
			fg = LIME
			border = LIME
		"glass":
			fill = Color("0c2427b0")
			border = Color("f9ffea70")
		"danger": fg = CORAL
	if r.has_point(mouse):
		fill = fill.lerp(Color.WHITE if pressed!=id else Color.BLACK,0.1)
		if style!="primary":
			border = MUTED
	if focus==targets.size():
		panel(r.grow(4),Color.TRANSPARENT,18,SKY)
	targets.append([r,id])
	panel(r,fill,mini(14,int(r.size.y/4)),border)
	var center := r.get_center()
	if text.is_empty():
		icon(symbol,center.x,center.y,minf(25,r.size.y*0.49),fg)
	elif arrow:
		icon(symbol,r.position.x+33,center.y,26,fg)
		label(r.position.x+61,center.y,text,sz,fg,1,r.size.x-98)
		icon("next",r.end.x-31,center.y,22,fg)
	else:
		var lead := 0 if symbol=="" else sz+13
		var text_width := minf(r.size.x-lead-8,fonts[0].get_string_size(text,HORIZONTAL_ALIGNMENT_LEFT,-1,sz).x+4)
		var start := center.x-(text_width+lead)*0.5
		icon(symbol,start+lead*0.36,center.y,sz+4,fg)
		label(start+lead,center.y,text,sz,fg,0,text_width,CENTER)

func slider(r: Rect2,id: String,fraction: float):
	if focus==targets.size():
		panel(r.grow(5),Color.TRANSPARENT,10,SKY)
	targets.append([r,id])
	var y := r.get_center().y
	var pos := Vector2(r.position.x+r.size.x*fraction,y)
	draw_line(Vector2(r.position.x,y),Vector2(r.end.x,y),EDGE,6)
	draw_line(Vector2(r.position.x,y),pos,LIME,6)
	draw_circle(pos,12,INK,true,-1,true)
	draw_circle(pos,10 if r.has_point(mouse) else 8,LIME,true,-1,true)

func badge(x: float,y: float):
	panel(Rect2(x,y,77,30),LIME,8)
	draw_circle(Vector2(x+15,y+15),3.8,INK,true,-1,true)
	label(x+26,y+15,"DEMO",13,INK,1)

func field(x: float,y: float,title: String,value: String,symbol: String):
	icon(symbol,x+10,y+10,19,LIME)
	label(x+28,y+10,title,13,MUTED,1)
	label(x,y+43,value,30,MILK,1)

func shortcut(x: float,y: float,key: String,hint: String):
	var w := maxi(32,key.length()*8+16)
	panel(Rect2(x,y,w,25),Color("152e3187"),6,Color("e1f5ed55"))
	label(x,y+12.5,key,13,MILK,0,w,CENTER)
	label(x+w+9,y+12.5,hint,15,Color("dce4da"))

func decimal(value: float, precision := 1) -> String:
	return String.num(value,precision).pad_decimals(precision)

func duration(seconds: float) -> String:
	var s := int(seconds)
	return "%02d:%02d:%02d"%[floori(s/3600.0),floori(s/60.0)%60,s%60]

func grade(slope: float) -> String:
	if absf(slope)<0.0005:
		return "0.0"
	return ("+" if slope>0 else "−")+decimal(absf(slope)*100)

func chart(r: Rect2, distance := -1.0):
	var route = app.route
	var dy: float = (r.size.y-18)/maxf(1,route.maximum-route.minimum)
	if profile_route!=route or profile_size!=r.size:
		profile_size = r.size
		profile_route = route
		profile.clear()
		for i in range(0,int(r.size.x)+1,2):
			var z: float = route.height(route.length*i/r.size.x)
			profile.append(Vector2(i,r.size.y-8-(z-route.minimum)*dy))
	draw_set_transform(r.position)
	for i in 3:
		var y := r.size.y*(1-i*0.39)
		draw_line(Vector2(0,y),Vector2(r.size.x,y),Color("a2caba33"))
	var area := profile.duplicate()
	area.append(r.size)
	area.append(Vector2(0,r.size.y))
	draw_colored_polygon(area,Color("cefb592a"))
	draw_polyline(profile,LIME,2.4,true)
	if distance>=0:
		var x: float = r.size.x*distance/route.length
		var pos := Vector2(x,r.size.y-8-(route.height(distance)-route.minimum)*dy)
		draw_line(Vector2(x,0),Vector2(x,r.size.y),MILK,1.6)
		draw_circle(pos,7.5,INK,true,-1,true)
		draw_circle(pos,5,MILK,true,-1,true)
	draw_set_transform(Vector2.ZERO)
