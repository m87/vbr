extends "res://ui/widgets.gd"

const SIDE := 1440
const BASE := Color("082228")
const PHOTO := Rect2(-48,0,1493.333,840)

var summary
var cover: Texture2D
var shade := mask([0.0,0.28,0.51,0.70],[Color("041c22f5"),Color("042026db"),Color("06262b84"),Color("06262b00")],false)
var fade := mask([0.65,0.84,1.0],[Color(BASE,0),Color(BASE,0.34),BASE],true)

func _ready():
	super()
	size = Vector2(SIDE,SIDE)
	texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS

func _draw():
	draw_rect(Rect2(0,0,SIDE,SIDE),BASE)
	draw_texture_rect(cover,PHOTO,false)
	draw_texture_rect(shade,PHOTO,false)
	draw_texture_rect(fade,PHOTO,false)
	icon("peaks",111,98,80,LIME)
	label(166,94,"vbr",79,MILK,2)
	draw_line(Vector2(82,255),Vector2(151,255),LIME,6)
	label(175,255,"VIRTUAL RIDE",34,LIME,1)
	value(68,371,decimal(summary.distance/1000,2),"km",180,773,2,LIME)
	label(83,506,summary.subtitle,43,MILK,1,750)
	draw_elevation()
	metric(78,"time","RIDE TIME",duration(summary.active),"")
	metric(435,"hill","ELEVATION GAIN",decimal(summary.ascent,0),"m")
	metric(779,"gauge","AVG. SPEED",decimal(summary.speed,1),"km/h")
	metric(1110,"bolt","AVG. POWER",decimal(summary.average,0),"W")
	draw_line(Vector2(78,1018),Vector2(1362,1018),EDGE,2)
	draw_power()

func value(x: float,y: float,amount: String,unit: String,sz: int,w: int,weight := 1,tint := MUTED):
	var font: FontFile = fonts[weight]
	var unit_size := roundi(sz*0.47)
	var gap := roundi(sz*0.2) if unit!="" else 0
	var space: float = w-fonts[1].get_string_size(unit,HORIZONTAL_ALIGNMENT_LEFT,-1,unit_size).x-gap
	while sz>25 and font.get_string_size(amount,HORIZONTAL_ALIGNMENT_LEFT,-1,sz).x>space:
		sz -= 1
	var baseline := roundf(y+(font.get_ascent(sz)-font.get_descent(sz))/2)
	var width := font.get_string_size(amount,HORIZONTAL_ALIGNMENT_LEFT,-1,sz).x
	draw_string(font,Vector2(x,baseline),amount,HORIZONTAL_ALIGNMENT_LEFT,-1,sz,MILK)
	draw_string(fonts[1],Vector2(x+width+gap,baseline),unit,HORIZONTAL_ALIGNMENT_LEFT,-1,unit_size,tint)

func metric(x: float,symbol: String,title: String,amount: String,unit: String):
	icon(symbol,x+16,864,32,LIME)
	label(x+47,864,title,25,MUTED,1)
	value(x-2,931,amount,unit,68,295 if x<1100 else 255)

func draw_elevation():
	var heights: PackedFloat64Array = summary.elevation
	var minimum := heights[0]
	var maximum := minimum
	for height in heights:
		minimum = minf(minimum,height)
		maximum = maxf(maximum,height)
	var scale := 99.0/maxf(16,maximum-minimum)
	var line := PackedVector2Array()
	for i in heights.size():
		line.append(Vector2(float(i)*SIDE/(heights.size()-1),794-(heights[i]-minimum)*scale))
	var area := line.duplicate()
	area.append(Vector2(SIDE,840))
	area.append(Vector2(0,840))
	draw_colored_polygon(area,BASE)
	draw_polyline(line,LIME,5,true)

func draw_power():
	var samples: PackedFloat64Array = summary.power
	label(78,1080,"Power",40,MILK,1)
	label(900,1080,"Peak    "+decimal(summary.peak,0)+" W",33,MUTED,1,462,RIGHT)
	var highest := 1.0
	for watts in samples:
		highest = maxf(highest,watts)
	var step := 1284.0/samples.size()
	for y in [1140,1222,1304]:
		draw_line(Vector2(78,y),Vector2(1362,y),EDGE,2)
	for i in samples.size():
		var ratio := samples[i]/highest
		var strength := smoothstep(0.23,1.0,ratio)
		var bar_color := Color("41b9b9").lerp(LIME,strength)
		var h := roundf(164*ratio)
		if h>0:
			draw_rect(Rect2(78+i*step,1304-h,step-3,h),bar_color)
	for i in 5:
		if summary.active<8 and i not in [0,4]:
			continue
		var elapsed: float = summary.active*i/4.0
		var stamp := duration(elapsed)
		if summary.active<1:
			stamp = decimal(elapsed,2)+" s"
		elif summary.active<3600:
			stamp = stamp.trim_prefix("00:")
		if i==0:
			label(78,1354,stamp,27,MUTED,1)
		elif i==4:
			label(1162,1354,stamp,27,MUTED,1,200,RIGHT)
		else:
			label(78+i*321-100,1354,stamp,27,MUTED,1,200,CENTER)
