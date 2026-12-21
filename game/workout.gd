extends RefCounted

const PRESETS := [
	[[300, 55], [480, 80], [120, 55], [480, 80], [180, 50]],
	[[300, 55], [300, 95], [180, 55], [300, 95], [180, 50]],
	[[300, 55], [120, 115], [120, 55], [120, 115], [120, 55], [120, 115], [180, 50]]
]

var duration: int
var _mode: String
var _ftp: int
var _plan: int
var _intensity: int
var _blocks: Array
var _rng := RandomNumberGenerator.new()
var _walk: Array[int] = []
var _seed: int
var _samples: Dictionary = {}

static func plans(mode: String) -> Array:
	match mode:
		"training": return ["Tempo", "Threshold", "Short intervals", "Custom"]
		"freeride": return ["Smooth hills", "Rolling walk", "Surges"]
	return []

static func intervals(plan: int) -> Array:
	if plan < 0 or plan >= PRESETS.size():
		return []
	return PRESETS[plan].duplicate(true)

func configure(mode: String, ftp: int, plan: int, intensity: int, seed_value: int, custom: Array = []) -> void:
	_mode = mode
	_ftp = maxi(1, ftp)
	_plan = clampi(plan, 0, 3 if mode == "training" else 2)
	_intensity = clampi(intensity, 50, 120)
	_seed = seed_value
	_rng.seed = _seed
	_walk = [_rng.randi_range(55, 85)]
	_samples.clear()
	_blocks = []
	duration = 1500 if mode == "ftp_test" else 0
	if mode == "training":
		for pair in (custom if _plan == 3 else intervals(_plan)):
			if pair is Array and pair.size() == 2 and int(pair[0]) > 0:
				_blocks.append([int(pair[0]), clampi(int(pair[1]), 1, 200)])
				duration += int(pair[0])

func _result(label: String, base: float, elapsed := 0.0, length := 0) -> Dictionary:
	var percent := roundi(base * _intensity / 100.0)
	return {"target_w": roundi(_ftp * percent / 100.0), "label": label,
		"remaining": ceili(length - elapsed), "progress": elapsed / length if length else 0.0,
		"percent": percent}

func _random_at(index: int, low: int, high: int) -> int:
	var random := RandomNumberGenerator.new()
	random.seed = hash([_seed, index])
	return random.randi_range(low, high)

func _freeride(active: float) -> Dictionary:
	var label: String = plans(_mode)[_plan]
	match _plan:
		0:
			var hill := floori(active / 60)
			var blend := smoothstep(0, 60, fmod(active, 60))
			return _result(label, lerpf(_random_at(hill, 45, 105), _random_at(hill + 1, 45, 105), blend))
		1:
			var step := floori(active / 12)
			while _walk.size() <= step:
				_walk.append(clampi(_walk.back() + _rng.randi_range(-8, 8), 45, 105))
			return _result(label, _walk[step])
	var cycle := floori(active / 90)
	var elapsed := fmod(active, 90)
	if elapsed < 30:
		return _result("Surge", _random_at(cycle, 95, 115), elapsed, 30)
	return _result("Recovery", _random_at(cycle, 45, 60), elapsed - 30, 60)

func info(active: float, slope: float) -> Dictionary:
	active = maxf(active, 0)
	match _mode:
		"freeride": return _freeride(active)
		"gpx": return _result("Virtual grade", clampf(65 + 500 * slope, 30, 120))
		"ftp_test":
			if active < 300:
				return _result("Warm-up", 0, active, 300)
			if active < duration:
				return _result("Self-paced effort", 0, active - 300, 1200)
		"training":
			for i in _blocks.size():
				var length: int = _blocks[i][0]
				if active < length:
					var label := "Block %d" % (i + 1)
					if _plan != 3:
						if i == 0: label = "Warm-up"
						elif i == _blocks.size() - 1: label = "Cooldown"
						elif i % 2 == 0: label = "Recovery"
						else: label = plans(_mode)[_plan]
					return _result(label, _blocks[i][1], active, length)
				active -= length
	var result := _result("Complete", 0)
	result.progress = 1.0
	return result

func record_second(active_second: int, average_w: float) -> void:
	if _mode == "ftp_test" and active_second > 300 and active_second <= 1500:
		if is_finite(average_w) and average_w >= 0:
			_samples[active_second] = average_w

func estimated_ftp() -> int:
	if _samples.size() != 1200:
		return 0
	var total := 0.0
	for watts in _samples.values():
		total += watts
	return roundi(0.95 * total / 1200)
