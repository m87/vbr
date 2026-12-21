extends SceneTree

var failures := 0

func check(ok: bool, message: String):
	if not ok:
		push_error(message)
		failures += 1

func _initialize():
	var radio = preload("res://bluetooth.gd").new()
	radio.accept({"type":"sample","source":"FTMS","power_w":0,"heart_rate_bpm":100},1000)
	radio.accept({"type":"sample","source":"Cycling Power","power_w":53},2000)
	radio.accept({"type":"sample","source":"FTMS","cadence_rpm":55},3000)
	check(radio.readings(5999).power_w==0 and radio.readings(6000).power_w==53,"Fallback power")
	check(not radio.readings(6000).has("heart_rate_bpm"),"FTMS heart rate expires")
	check(radio.readings(7000)=={"cadence_rpm":55,"cadence_source":"FTMS"},"Independent cadence")
	radio.accept({"type":"device","id":"bike","roles":["trainer","hr"]},7100)
	radio.accept({"type":"device","id":"strap","roles":["hr"]},7200)
	check(not radio.hr.id and not radio.trainer.id,"Scan without automatic selection")
	radio.trainer.reset("bike")
	check(radio.candidates("hr").size()==1 and radio.candidates("hr")[0].id=="strap","Separate strap")
	radio.hr.reset("strap")
	var belt := {"type":"sample","source":"HR","role":"hr","seq":radio.hr.seq,"heart_rate_bpm":128}
	radio.accept(belt,8000)
	radio.accept({"type":"sample","source":"FTMS","power_w":0,"heart_rate_bpm":98},15000)
	check(radio.readings(17999).heart_rate_bpm==128 and radio.readings(17999).heart_rate_source=="HR","Strap takes priority")
	check(radio.readings(18000).heart_rate_bpm==98 and radio.readings(18000).heart_rate_source=="FTMS","Fall back to FTMS after 10 s")
	radio.accept(belt,18100)
	radio.accept({"type":"sample","source":"HR","role":"hr","heart_rate_bpm":null},18200)
	check(radio.readings(18200).heart_rate_bpm==98,"Loss of skin contact")
	radio.accept({"type":"sample","source":"FTMS","role":"hr","power_w":900,"heart_rate_bpm":107},18300)
	check(radio.readings(18300).power_w==0 and radio.readings(18300).heart_rate_bpm==98,"Ignore invalid source")
	radio.accept(belt,18400)
	radio.disconnect_role("hr")
	radio.accept(belt,18500)
	check(radio.readings(18500).heart_rate_bpm==98 and radio.trainer.id=="bike","Late sample after disconnect")
	radio.accept({"type":"sample","source":"FTMS","power_w":175},20000)
	check(radio.readings(20000)=={"power_w":175,"power_source":"FTMS"},"Ride without heart rate")
	quit(failures)
