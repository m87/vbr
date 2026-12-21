extends Node2D

const DARK = Color("10212b")
const WHITE = Color("edf8e9")
const RED = Color("ff562c")
const SHADE = Color("ad2c24")
const SKIN = Color("f49e65")
const TAN = Color("a74e3d")
var turns := 0.0
var revolutions := 0.0

func set_pose(point: Vector2, angle: float, distance: float, cranks: float):
	position = point
	scale = Vector2.ONE*0.77
	rotation = angle
	turns = cranks
	revolutions = distance / (0.34*TAU)
	queue_redraw()

func line(color: Color, width: float, xy: Array):
	var points := PackedVector2Array()
	for i in range(0,xy.size(),2):
		points.append(Vector2(xy[i],xy[i+1]))
	draw_polyline(points,color,width,true)

func shape(color: Color, xy: Array):
	var points := PackedVector2Array()
	for i in range(0,xy.size(),2):
		points.append(Vector2(xy[i],xy[i+1]))
	draw_colored_polygon(points,color)

func wheel(x: float):
	var center := Vector2(x,0)
	draw_circle(center,32,DARK,false,5,true)
	draw_circle(center,33,WHITE,false,0.9,true)
	draw_circle(center,29,Color("527783"),false,1,true)
	for i in 10:
		var ray := Vector2.from_angle(PI*i/10+TAU*revolutions)
		draw_line(center-ray*29,center+ray*29,Color(0,0.15,0.23,0.65),0.92,true)
	draw_circle(center,4,DARK)
	draw_circle(center,1.8,WHITE)
	draw_arc(center,31,TAU*revolutions,TAU*revolutions+0.24,5,WHITE,1.9,true)

func leg(pedal: Vector2, near: bool):
	var hip := Vector2(35,-74)
	var ankle := pedal-Vector2(7,6)
	var delta := ankle-hip
	var knee := (hip+ankle)*0.5+delta.orthogonal().normalized()*sqrt(maxf(0,2116-delta.length_squared()*0.25))
	var skin := SKIN if near else TAN
	var sock := WHITE if near else Color("94adb0")
	draw_line(hip,knee,skin,13,true)
	draw_circle(knee,6.45,skin,true,-1,true)
	draw_line(knee,ankle,skin,8.5,true)
	draw_line(knee,knee.lerp(ankle,0.48),skin,10,true)
	draw_line(hip,hip.lerp(knee,0.72),Color("223947") if near else DARK,20,true)
	draw_line(ankle.lerp(knee,0.34),ankle,sock,9.5,true)
	draw_line(pedal-Vector2(12,1),pedal+Vector2(9,1),DARK,5,true)
	draw_line(ankle-Vector2(3,0),pedal+Vector2(7,-2),sock,6,true)

func frame():
	draw_circle(Vector2.ZERO,7,DARK,false,1.8,true)
	line(DARK,1.9,[0,-7,48,-10,48,14,0,7])
	line(DARK,4.6,[0,0,37,-47,49,5,0,0])
	line(WHITE,2,[0,0,37,-47,49,5,0,0])
	line(DARK,6.6,[37,-47,94,-56,98,-42,49,5])
	line(Color("8bf7dd"),4,[37,-47,94,-56,98,-42,49,5])
	line(DARK,4.6,[108,0,99,-28,91,-67,105,-70])
	line(WHITE,2,[107,-4,99,-28,95,-42])
	line(DARK,5,[101,-70,113,-69,115,-61,111,-55,104,-54])
	line(DARK,4,[37,-47,33,-65])
	line(DARK,6,[22,-66,46,-65])
	line(RED,2,[23,-67,37,-67])
	line(DARK,9,[56,-28,60,-13])
	line(Color("ffb740"),7,[56,-28,60,-13])
	draw_circle(Vector2(49,5),10,DARK)
	draw_circle(Vector2(49,5),7.5,Color("7f9da7"),false,1.4,true)

func torso():
	line(TAN,10,[80,-111,101,-94,107,-72])
	line(TAN,12,[83,-113,101,-125])
	draw_circle(Vector2(36,-76),13,DARK,true,-1,true)
	shape(SHADE,[23,-81,32,-98,60,-116,81,-126,93,-118,88,-97,58,-83,54,-74])
	shape(RED,[24,-84,33,-100,56,-117,78,-125,91,-121,79,-100,48,-87])
	shape(Color("ff9d50"),[31,-97,56,-117,80,-125,66,-116,30,-91])
	shape(Color("e43624"),[35,-83,72,-109,56,-88,51,-79])
	shape(WHITE,[47,-110,51,-113,62,-92,58,-90])
	line(SKIN,9,[86,-111,90,-86,108,-70])
	line(Color("ffbc7b"),3,[93,-88,109,-72])
	line(SHADE,16,[83,-118,87,-99])
	line(RED,13,[85,-115,90,-100])
	line(WHITE,2,[81,-98,96,-101])
	line(DARK,9,[105,-73,112,-69])
	shape(SKIN,[91,-135,100,-143,117,-136,116,-127,119,-124,115,-123,110,-115,101,-119,95,-127])
	shape(DARK,[90,-133,103,-136,110,-126,105,-129,102,-126,109,-116,106,-116,99,-126,94,-124])
	shape(DARK,[104,-132,120,-130,117,-124,111,-124])
	line(Color("35c7c7"),2,[113,-129,118,-128])
	shape(DARK,[85,-138,92,-148,106,-151,119,-144,122,-134,100,-131,92,-128])
	shape(WHITE,[84,-139,92,-149,107,-151,119,-144,121,-136,100,-134,91,-130])
	shape(Color("8da8b0"),[84,-139,96,-139,91,-130])
	for i in 3:
		line(DARK,3,[94+i*8,-145+i,99+i*8,-139+i])

func _draw():
	draw_set_transform(Vector2(-54,-34))
	line(Color(0.06,0.12,0.17,0.35),5,[-17,36,125,36])
	wheel(0)
	wheel(108)
	var crank := Vector2.from_angle(turns*TAU)*17
	var center := Vector2(49,5)
	draw_line(center,center-crank,DARK,4,true)
	leg(center-crank,false)
	frame()
	draw_line(center,center+crank,DARK,4,true)
	draw_circle(center,2,WHITE)
	leg(center+crank,true)
	torso()
