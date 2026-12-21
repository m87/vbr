extends RefCounted

const UPDATE_MS := 1000
const RISE_W := 10
const START_W := 60
const MIN_RPM := 35

var available := false
var enabled := false
var minimum := 0
var maximum := 0
var step := 1
var confirmed := 0
var requested := 0
var state := "off"
var warning := ""
var uncertain := false
var last_send := -1
var slow_since := -1

func capabilities(event: Dictionary):
	minimum = maxi(0,int(event.get("min_w",0)))
	maximum = int(event.get("max_w",0))
	step = maxi(1,int(event.get("step_w",1)))
	available = event.get("erg",false) and minimum<=START_W and maximum>=START_W
	if not available:
		enabled = false

func feedback(event: Dictionary):
	match event.state:
		"active":
			if state in ["starting","active"]:
				state = "active"
				confirmed = int(event.watts)
		"error":
			if event.get("reconnect",false):
				available = false
				uncertain = true
				fault("ERG state unknown. Check the trainer and reconnect.")
			else:
				fault(event.get("message","Trainer rejected ERG control."))
		"released":
			if state!="releasing" and state!="off":
				fault(event.get("message","Trainer control ended."))
			else:
				state = "off"
				confirmed = 0

func fault(reason: String):
	warning = reason
	enabled = false
	state = "off"
	confirmed = 0
	requested = 0

func arm():
	if available and state=="off":
		warning = ""
		uncertain = false
		enabled = true

func connection_lost():
	available = false
	enabled = false
	if state!="off" or uncertain:
		uncertain = true
		fault("ERG reset unconfirmed. Check the trainer before riding.")
	slow_since = -1

func reset_status() -> String:
	if state=="releasing":
		return "Waiting for the trainer to confirm reset…"
	return warning if uncertain else ""

func release(seq: int, disarm := true) -> Dictionary:
	slow_since = -1
	if disarm:
		enabled = false
	if state not in ["starting","active"]:
		return {}
	state = "releasing"
	requested = 0
	return {"cmd":"release","role":"trainer","seq":seq}

func update(seq: int, now: int, sample: Dictionary, target: int, ceiling: int) -> Dictionary:
	if not enabled or not available or state=="releasing":
		return {}
	if not sample.has("power_w") or target<=0 or ceiling<minimum:
		return release(seq)
	if sample.power_w<=0 or (sample.has("cadence_rpm") and sample.cadence_rpm<MIN_RPM):
		if slow_since<0:
			slow_since = now
		if state!="off" and now-slow_since>=1500:
			warning = "ERG off. Pause to re-enable after you start pedaling."
			return release(seq)
		return {}
	slow_since = -1
	var initial := state=="off"
	if not initial and now-last_send>=4500:
		warning = "ERG off after a delayed update."
		return release(seq)
	if not initial and now-last_send<UPDATE_MS:
		return {}
	var limit := mini(maximum,ceiling)
	var goal := clampi(target,minimum,limit)
	var next := mini(goal,START_W if initial else requested+maxi(step,RISE_W))
	next = minimum+floori(float(next-minimum)/step)*step
	if next<=0 or next>limit:
		warning = "ERG off. This power range is unsupported."
		return release(seq)
	requested = next
	last_send = now
	var cmd := {"cmd":"target","role":"trainer","seq":seq,"watts":next}
	if initial:
		state = "starting"
		cmd.activate = true
	return cmd

func description() -> String:
	if state=="releasing":
		return "Releasing ERG…"
	if not enabled:
		return "ERG off" if available else "Manual resistance"
	if state=="starting":
		return "Requesting ERG…"
	if state=="active":
		return "ERG  %d W" % confirmed
	return "ERG ready · Pedal to start"
