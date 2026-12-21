extends RefCounted

signal second
const STEP = 1.0/60
var route
var ticks := 0
var active := 0.0
var duration := 0
var mass: float
var speed: float
var distance := 0.0
var ascent := 0.0
var cranks := 0.0
var power_sum := 0.0
var peak_power := 0.0
var power_seconds := PackedFloat64Array()
var _previous_sum := 0.0
var paused := false
var finished := false
var _time := 0.0
var _last := 0.0
var _previous_cranks := 0.0
var _speed := 0.0

func _init(profile, kg := 85.0, initial_speed := 0.0):
	route = profile
	mass = kg
	speed = initial_speed
	_speed = speed

func advance(dt: float, sample: Dictionary):
	if paused or finished or not sample.has("power_w"):
		return
	_time += maxf(0,dt)
	while _time + 1e-10 >= STEP and not finished:
		_time -= STEP
		_integrate(maxf(0,sample.power_w),sample.get("cadence_rpm",0))
		if ticks % 60 == 0:
			power_seconds.append((power_sum-_previous_sum)/60.0)
			_previous_sum = power_sum
			second.emit()

func power_trace() -> PackedFloat64Array:
	var trace := power_seconds.duplicate()
	var partial := ticks%60
	if partial:
		trace.append((power_sum-_previous_sum)/partial)
	return trace

func _integrate(power: float, cadence: float):
	_last = distance
	_speed = speed
	_previous_cranks = cranks
	var grade: float = route.slope(distance)
	var horizontal := 1/sqrt(1 + grade*grade)
	var traction := minf(300.0,0.97*power/maxf(1,speed))
	var drag := mass*9.81*horizontal*(grade+0.0045) + 0.21*speed*speed
	speed = maxf(0, speed + STEP*(traction-drag)/mass)
	distance = _last+(speed+_speed)*0.5*horizontal*STEP
	if not duration and not route.repeating:
		distance = minf(route.length,distance)
	ascent += maxf(0,route.height(distance)-route.height(_last))
	cranks += cadence * STEP/60
	ticks += 1
	active = ticks*STEP
	power_sum += power
	peak_power = maxf(peak_power,power)
	finished = ticks>=duration*60 if duration else not route.repeating and distance>=route.length

func frame() -> Dictionary:
	var f := 1.0 if finished else clampf(_time/STEP,0,1)
	return {"distance":lerpf(_last,distance,f), "speed":lerpf(_speed,speed,f),
		"cranks":lerpf(_previous_cranks,cranks,f)}

static func demo(watts: int, elapsed: float) -> Dictionary:
	return {"power_w":watts,
		"cadence_rpm":roundi(53+watts*0.16+2*sin(elapsed/4)) if watts else 0,
		"heart_rate_bpm":int(87+(12+watts*0.22)*(1-exp(-elapsed/24)))}
