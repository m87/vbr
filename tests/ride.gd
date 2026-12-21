extends SceneTree

const Route = preload("res://route.gd")
const Ride = preload("res://ride.gd")
var failures := 0

func check(condition: bool, message: String):
	if not condition:
		printerr(message)
		failures += 1

func _initialize():
	var control = Route.new(Route.MOUNTAIN,"Reference segment",true)
	var route = Route.new()
	for i in [0,55,110]:
		check(abs(control.slope(i)-(1-i/55.0)*0.06)<1e-7,"grade")
	check(abs(rad_to_deg(atan(control.slope(0)))-3.43)<0.01,"road angle")
	var ride = Ride.new(control,85,7.6)
	for s in [6,16]:
		ride.advance(s-ride.active,Ride.demo(200,s))
		print(s," s   ",ride.speed*3.6," km/h   ",ride.distance," m")
		check(abs(ride.speed*3.6 - (21.6 if s==6 else 35))<0.25,"speed")
	var first := -1.0
	for fps in [30,60,120]:
		ride = Ride.new(route)
		for frame in 180*fps:
			ride.advance(1.0/fps,Ride.demo(180 if floori(frame/float(fps))%3 else 240,ride.active))
		var dist = ride.distance
		print(fps," fps   ", dist, " m")
		if first < 0:
			first = dist
		check(abs(first-dist)<1e-6,"frame rate independence")
		ride.paused = true
		ride.advance(25,Ride.demo(180,0))
		check(ride.distance==dist,"pause")
		ride.paused = false
		ride.advance(0.01,Ride.demo(180,0))
		check(ride.distance-dist<0.15,"position jump")
	ride = Ride.new(route)
	ride.advance(1,Ride.demo(0,0))
	check(ride.distance==0,"start")
	var speeds := []
	for d in [160,720,3030,4000]:
		while ride.distance < d and ride.active < 1200:
			ride.advance(Ride.STEP,Ride.demo(180,ride.active))
		speeds.append(ride.speed*3.6)
	print("180 W   ", speeds, " km/h   ",ride.distance, " m   +", ride.ascent," m")
	check(ride.finished and speeds[0]>speeds[1] and speeds[0]<speeds[2],"full ride")
	check(abs(ride.ascent-route.ascent)<0.02,"elevation gain")
	ride = Ride.new(route,85,5)
	ride.advance(2,Ride.demo(0,0))
	check(ride.speed>0 and ride.speed<5,"coasting")
	ride.distance = 2800
	ride.advance(1,Ride.demo(0,0))
	check(ride.speed>5,"descent")
	quit(failures)
