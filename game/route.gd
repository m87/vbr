extends RefCounted

const MOUNTAIN = [[0,370],[190,370],[440,378],[780,393],[965,396],[1360,383],
	[1600,383],[1880,392],[2200,409],[2500,420],[2640,420],[3060,397],[3500,380],
	[3800,380],[4000,384]]
const K = PI / 110.0

var title: String
var length: float
var ascent: float
var reference: bool
var imported: bool
var repeating := false
var minimum: float
var maximum: float
var _heights := PackedFloat64Array()
var _gradients := PackedFloat64Array()
var _step: float

func _init(points: Array = MOUNTAIN, route_title := "Pine Pass", control := false):
	title = route_title
	reference = control
	imported = points != MOUNTAIN
	if reference:
		length = 123.0
		minimum = height(length)
		maximum = height(55)
		ascent = maximum
		return
	length = points.back()[0]
	var count := clampi(ceili(length), 2, 1000000)
	_step = length/count
	var cumulative := PackedFloat64Array([0.0])
	for i in range(1, points.size()):
		var a = points[i-1]
		var b = points[i]
		cumulative.append(cumulative[i-1] + (b[0]-a[0])*(a[1]+b[1])*0.5)
	var window := minf(25.0, length*0.25)
	for i in count+1:
		var left := _area(points, cumulative, i*_step-window)
		var right := _area(points, cumulative, i*_step+window)
		_heights.append((right[0]-left[0])/(2*window))
		_gradients.append((right[1]-left[1])/(2*window))
	var start_fix: float = points[0][1] - _heights[0]
	var end_fix: float = points.back()[1] - _heights[count]
	minimum = INF
	maximum = -INF
	for i in count+1:
		var start := maxf(0, 1-i*_step/window)
		var end := maxf(0, 1-(length-i*_step)/window)
		_heights[i] += start_fix*start*start + end_fix*end*end
		_gradients[i] += 2*(end_fix*end-start_fix*start)/window
		if i:
			ascent += maxf(0, _heights[i]-_heights[i-1])
		minimum = minf(minimum, _heights[i])
		maximum = maxf(maximum, _heights[i])

func _area(points: Array, cumulative: PackedFloat64Array, s: float) -> Array:
	var lo := 0
	var hi := points.size()-1
	while hi-lo > 1:
		var mid := (lo+hi)>>1
		if points[mid][0] <= s:
			lo = mid
		else:
			hi = mid
	var a = points[lo]
	var b = points[hi]
	var h := lerpf(a[1],b[1],(s-a[0])/float(b[0]-a[0]))
	return [cumulative[lo]+(s-a[0])*(a[1]+h)*0.5, h]

func _curve(s: float, derivative: bool) -> float:
	s = clampf(s,0,length)
	if reference:
		return 0.06*cos(K*s) if derivative else 0.06/K*sin(K*s)
	var i := mini(floori(s/_step),_heights.size()-2)
	var t := s/_step - i
	var delta := (_heights[i+1]-_heights[i])/_step
	var c := 3*delta-2*_gradients[i]-_gradients[i+1]
	var d := _gradients[i]+_gradients[i+1]-2*delta
	if derivative:
		return _gradients[i]+t*(2*c+t*3*d)
	return _heights[i]+_step*t*(_gradients[i]+t*(c+t*d))

func slope(s: float) -> float:
	if repeating and s>=length:
		s = fmod(s,length)
	return _curve(s,true)

func height(s: float) -> float:
	if repeating and s>=length:
		return floorf(s/length)*(_heights[-1]-_heights[0])+_curve(fmod(s,length),false)
	return _curve(s,false)
