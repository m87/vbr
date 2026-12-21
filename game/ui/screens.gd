extends "res://ui/planner.gd"

const UPLOAD = "https://www.strava.com/upload/select"
var cover: Texture2D
var masks := {}

func _ready():
	super()
	cover = app.texture("cover")
	masks.home = mask([0.0,0.27,0.56,0.74],[Color("041a20f7"),Color("082126e3"),Color("0b272a5e"),Color("0e202600")],false)
	masks.floor = mask([0.74,1.0],[Color("06171b00"),Color("06171bb0")],true)
	masks.card = mask([0.28,1.0],[Color(DECK,0),DECK],true)

func _draw():
	targets.clear()
	match app.page:
		"home": home()
		"setup": setup()
		"intervals": intervals()
		"ride": ride()
		"summary": summary()
		"devices": devices()
	if app.sensors and app.page in ["summary","setup","devices"] and app.sensors.resistance.reset_status():
		label(60,694,app.sensors.resistance.reset_status(),17,CORAL,0,1160,CENTER)
	elif app.notice:
		label(60,694,app.notice,17,CORAL,0,1160,CENTER)
	if app.overlay!="":
		targets.clear()
		draw_rect(Rect2(0,0,1280,720),Color("05161ab2"))
		match app.overlay:
			"pause": pause_panel()
			"help": help_panel()
			"ftp": ftp_panel()

func home():
	var window := Rect2(0,0,1280,720)
	draw_texture_rect(cover,window,false)
	draw_texture_rect(masks.home,window,false)
	draw_texture_rect(masks.floor,window,false)
	icon("peaks",117,62,53,LIME)
	label(161,62,"INDOOR CYCLING",16,MILK,1)
	button(Rect2(1084,35,46,46),"help","","help","glass")
	button(Rect2(1142,35,46,46),"full","","full","glass")
	button(Rect2(1200,35,46,46),"close","","close","glass")
	button(Rect2(899,35,170,46),"strava","Strava settings","","glass",16)
	label(84,228,"vbr",143,MILK,2,620)
	label(94,344,"Choose how you want to ride.",23,Color("d4e4dc"))
	button(Rect2(92,397,360,68),"trainer","Ride with a trainer","bluetooth","primary",21,true)
	button(Rect2(92,481,360,68),"demo","Try the demo","play","glass",21,true)
	button(Rect2(92,566,360,50),"ftp","FTP   ·   "+(str(app.ftp)+" W" if app.ftp_set else "Set or test"),"bolt","glass",18,true)
	shortcut(92,649,"F11","Full screen")
	shortcut(258,649,"Tab","Navigate")
	icon("peaks",1055,660,31,LIME)
	label(1082,660,"Pine Pass",20,MILK,1)

func ride():
	var active = app.ride
	var state: Dictionary = active.frame()
	var sample: Dictionary = app.sample
	var route = app.route
	var meter: bool = app.view==2
	var y := 194 if meter else 24
	panel(Rect2(28,y,1224,180 if meter else 112),BOARD,20)
	var names := ["POWER","SPEED","CADENCE","HEART RATE","GRADE"]
	var units := ["W","km/h","rpm","bpm","%"]
	var values := [decimal(sample.power_w,0) if sample.has("power_w") else "—",decimal(state.speed*3.6),"—",
		decimal(sample.heart_rate_bpm,0) if sample.has("heart_rate_bpm") else "—",grade(route.slope(state.distance))]
	if sample.has("cadence_rpm"):
		values[2] = decimal(sample.cadence_rpm,1 if fmod(sample.cadence_rpm,1)>0.01 else 0)
	var symbols := ["bolt","gauge","cadence","heart","hill"]
	for i in 5:
		var x := 56+i*218
		if i:
			draw_line(Vector2(x-22,y+21),Vector2(x-22,y+(154 if meter else 91)),EDGE)
		icon(symbols[i],x+11,y+28,20,[LIME,MUTED,MUTED,CORAL,MUTED][i])
		label(x+30,y+27,names[i],14,MUTED,1)
		var font_size := 62 if meter else 50
		while fonts[1].get_string_size(values[i],HORIZONTAL_ALIGNMENT_LEFT,-1,font_size).x>(186 if meter else 132):
			font_size -= 2
		label(x,y+(82 if meter else 67),values[i],font_size,LIME if i==0 else MILK,1,194)
		if meter:
			label(x,y+139,units[i],18,MUTED)
		else:
			label(x+126,y+73,units[i],14,MUTED,0,65,RIGHT)
	button(Rect2(1151,y+(58 if meter else 24),68,64),"pause","","pause")
	var by := 66 if meter else 152
	if app.demo:
		badge(32,by)
		panel(Rect2(122,by,183,30),Color("062127c5"),8)
		label(122,by+15,"Simulated data",15,MILK,0,183,CENTER)
	button(Rect2(1059,by-5,193,42),"view",VIEWS[app.view]+"   ·   V","eye","glass",16)
	workout_banner(meter)
	if app.view==0:
		panel(Rect2(28,518,232,31),Color("0c2124bb"),8)
		label(28,534,"Vertical scale exaggerated",15,MILK,0,232,CENTER)
	panel(Rect2(28,564,1224,132),BOARD,20)
	field(52,595,"DISTANCE",decimal(state.distance/1000,2)+" km","route")
	field(227,595,"TIME",duration(active.active),"time")
	field(388,595,"ELEVATION GAIN",decimal(active.ascent,0)+" m","hill")
	draw_line(Vector2(515,587),Vector2(515,672),EDGE)
	label(543,592,route.title,17,MILK,1,255)
	var progress := decimal(route.length/1000,2)+" km"
	if route.repeating:
		progress = "Lap %d"%(1+floori(state.distance/route.length))
		if app.mode=="freeride" and active.duration:
			progress = duration(active.duration-active.active)+" left"
	label(800,592,progress,16,MUTED,0,142,RIGHT)
	chart(Rect2(544,607,396,67),fmod(state.distance,route.length) if route.repeating else state.distance)
	draw_line(Vector2(966,587),Vector2(966,672),EDGE)
	if app.demo:
		label(993,598,"Demo power",18,MILK,1)
		label(1126,598,str(sample.power_w)+" W",20,LIME,1,98,RIGHT)
		slider(Rect2(1000,612,216,39),"power",clampf(sample.power_w/500.0,0,1))
		label(992,662,"0 W",14,MUTED)
		label(1144,662,"500 W",14,MUTED,0,80,RIGHT)
	else:
		field(1000,595,"ELEVATION",decimal(route.height(state.distance),0)+" m","peaks")

func pause_panel():
	panel(Rect2(370,133,540,454),DECK,24,EDGE)
	icon("pause",424,190,30,LIME)
	label(453,188,"Paused",36,MILK,1)
	if app.pause_reason:
		label(412,244,app.pause_reason,17,CORAL if app.missing else LIME,0,456)
	else:
		label(412,244,app.route.title+"   ·   "+decimal(app.ride.distance/1000,2)+" km",18,MUTED,0,456)
	if app.missing:
		label(410,314,"Waiting for the trainer",20,MUTED,1,460,CENTER)
	else:
		button(Rect2(410,284,460,60),"pause","Resume with ERG" if app.can_control() and app.sensors.resistance.enabled else "Resume","play","primary",20)
	if app.can_control():
		button(Rect2(410,357,221,54),"view",VIEWS[app.view],"eye")
		button(Rect2(646,357,224,54),"control","ERG   ·   "+("On" if app.sensors.resistance.enabled else "Off"),"bolt")
	else:
		button(Rect2(410,357,460,54),"view","View   ·   "+VIEWS[app.view],"eye")
	button(Rect2(410,425,460,54),"help","Help & shortcuts","help")
	button(Rect2(410,493,460,54),"finish","End ride","flag","danger")
	if app.sensors and app.sensors.resistance.reset_status():
		label(391,567,app.sensors.resistance.reset_status(),15,CORAL,1,498,CENTER)

func help_panel():
	panel(Rect2(370,133,540,454),DECK,24,EDGE)
	label(408,185,"Help & shortcuts",31,MILK,1)
	button(Rect2(829,162,45,45),"back","","close")
	var keys := ["Space","Esc","V","F11","↑  ↓","R"]
	var hints := ["Start, pause or resume","Open menu or go back","Change ride view","Full screen","Adjust demo power by 5 W","Disable ERG immediately"]
	for i in keys.size():
		shortcut(410,228+i*35,keys[i],hints[i])
	label(409,459,"You can also upload a saved FIT file manually.",17)
	label(409,505,UPLOAD,18,LIME)
	button(Rect2(818,481,53,50),"copy","","copy")

func summary():
	header("Ride summary")
	var state = app.ride
	var testing: bool = app.mode=="ftp_test"
	var result: int = app.estimate()
	var title := "Workout complete!" if state.duration else "Route complete!"
	if testing:
		title = ("FTP estimate   ·   %d W" % result) if result else "FTP test incomplete"
	elif not state.finished:
		title = "Ride finished"
	if app.demo:
		demo_summary(title)
		return
	photo_preview()
	panel(Rect2(546,110,674,555),DECK,23,EDGE)
	icon("flag",591,159,30,LIME)
	label(622,159,title,34,MILK,1,564)
	var detail := "Trainer power   ·   Virtual speed, distance and elevation"
	if testing:
		detail = "20 min average   ·   %d W      Estimated FTP   ·   95%% of average power"%roundi(app.effort_sum/1200.0) if result else "Ride for 20 minutes without pausing after the warm-up to get an estimate."
	label(576,204,detail,17,MUTED,0,615)
	field(576,240,"DISTANCE",decimal(state.distance/1000,2)+" km","route")
	field(736,240,"TIME",duration(state.active),"time")
	field(886,240,"ELEVATION GAIN",decimal(state.ascent,0)+" m","hill")
	field(1058,240,"AVG. POWER",decimal(state.power_sum/maxi(1,state.ticks),0)+" W","bolt")
	label(576,332,"Elapsed time   "+duration(app.logbook.elapsed())+"      ·      Average speed   "+decimal(3.6*state.distance/maxf(0.01,state.active))+" km/h",17,MUTED)
	draw_line(Vector2(576,359),Vector2(1190,359),EDGE)
	button(Rect2(576,379,285,45),"with_hr","Include heart rate   ·   "+("Yes" if app.include_hr else "No"),"check" if app.include_hr else "heart","selected" if app.include_hr else "")
	label(882,402,"FIT and Strava only. GPS is excluded.",16,MUTED,0,310,RIGHT)
	button(Rect2(576,441,285,50),"fit","Save FIT file","save","selected",17)
	if app.logbook.ride_id():
		button(Rect2(878,441,312,50),"strava","Upload to Strava","upload","selected",17)
	if app.saved_fit:
		label(576,527,app.saved_fit.get_file(),17,LIME,0,385)
		button(Rect2(978,506,212,42),"folder","Show FIT in folder","folder")
	else:
		label(576,527,"Add the JPG to your activity under Media on Strava.",17,MUTED,0,614)
	if result>0 and result<=1000 and not app.test_saved:
		button(Rect2(576,579,285,57),"use_test","Set FTP to %d W"%result,"check","primary",19)
	else:
		button(Rect2(576,579,285,57),"replay","FTP saved   ·   Test again" if app.test_saved else "Ride again","repeat","primary",19)
	button(Rect2(878,579,312,57),"choose","Ride setup","peaks","",19)

func photo_preview():
	var photo = app.photo
	panel(Rect2(60,110,464,555),DECK,23,EDGE)
	if photo and photo.preview:
		draw_texture_rect(photo.preview,Rect2(76,126,432,432),false)
	if not photo or photo.pending:
		label(76,347,"Preparing your ride image…",19,MUTED,1,432,CENTER)
	elif photo.available():
		button(Rect2(76,582,208,54),"show_photo","Show JPG","folder","",17)
		button(Rect2(298,582,210,54),"copy_photo","Path copied" if photo.copied else "Copy JPG path","check" if photo.copied else "copy","",17)
	else:
		panel(Rect2(76,490,432,68),INK,10)
		label(82,524,photo.error if photo.error else "Ride image missing",16,CORAL,1,420,CENTER)
		button(Rect2(76,582,432,54),"retry_photo","Save image again","repeat","",17)

func demo_summary(title: String):
	var state = app.ride
	panel(Rect2(193,137,894,510),DECK,23,EDGE)
	icon("flag",248,190,36,LIME)
	label(279,190,title,38,MILK,1)
	badge(963,178)
	label(234,252,app.route.title+"   ·   All ride data is simulated.",18,MUTED,0,800)
	field(236,299,"DISTANCE",decimal(state.distance/1000,2)+" km","route")
	field(447,299,"TIME",duration(state.active),"time")
	field(655,299,"ELEVATION GAIN",decimal(state.ascent,0)+" m","hill")
	field(866,299,"AVG. POWER",decimal(state.power_sum/maxi(1,state.ticks),0)+" W","bolt")
	chart(Rect2(237,392,800,97),fmod(state.distance,app.route.length) if app.route.repeating else state.distance)
	button(Rect2(235,546,392,62),"replay","Ride again","repeat","primary",19)
	button(Rect2(649,546,395,62),"choose","Ride setup","peaks","",20)

func device_slot(role: String, y: float):
	var sensors = app.sensors
	var link = sensors.links[role]
	var trainer := role=="trainer"
	var choices: Array = sensors.candidates(role)
	var index := clampi(app.device_page[role],0,maxi(0,choices.size()-1))
	app.device_page[role] = index
	icon("bolt" if trainer else "heart",102,y,22,LIME if trainer else CORAL)
	label(124,y,"Trainer" if trainer else "Heart rate monitor",20,MILK,1)
	if not trainer:
		label(316,y,"Optional",15,MUTED)
	if choices.size()>1:
		if index>0:
			button(Rect2(551,y-17,36,34),"less:"+role,"","back")
		label(587,y,"%d / %d"%[index+1,choices.size()],15,MUTED,0,70,CENTER)
		if index+1<choices.size():
			button(Rect2(657,y-17,36,34),"more:"+role,"","next")
	var rect := Rect2(88,y+30,605,91)
	if not choices:
		panel(rect,TILE,14,EDGE)
		var heading := "No trainer found" if trainer else "No monitor found"
		var hint := "Turn on Bluetooth and pedal to wake up your trainer." if trainer else "You can ride without a monitor or use heart rate from your trainer."
		label(109,y+60,"Scanning…" if sensors.scanning else heading,18,MILK,1)
		label(109,y+92,hint,15,MUTED)
		return
	var device: Dictionary = choices[index]
	var selected: bool = device.id==link.id
	var connected: bool = selected and link.state=="Connected"
	panel(rect,TILE,14,LIME if connected else EDGE)
	var status: String = device.capabilities if trainer else "Bluetooth heart rate"
	if connected and not trainer and app.sample.get("heart_rate_source")!="HR":
		status = "Check strap contact" if link.no_contact else "Waiting for a reading"
	if selected:
		status = link.state+"   ·   "+status
	label(109,y+59,device.name,20,MILK,1,385)
	label(109,y+92,status,15,LIME if connected else MUTED,0,395)
	if selected:
		button(Rect2(530,y+51,145,48),"disconnect:"+role,"Disconnect","close")
	else:
		button(Rect2(530,y+51,145,48),"pair:"+role+":"+device.id,"Connect","bluetooth","primary")

func measurement(y: float, title: String, symbol: String, field_name: String, unit: String):
	var data: Dictionary = app.sample
	var available := data.has(field_name)
	var value := "—"
	var source := "No reading"
	if available:
		value = decimal(data[field_name],1 if field_name=="cadence_rpm" and fmod(data[field_name],1)>0 else 0)
		source = data.get(field_name.rsplit("_",true,1)[0]+"_source","")
		if source=="HR":
			source = "Bluetooth monitor"
		elif field_name=="heart_rate_bpm":
			source = "Trainer · FTMS"
	icon(symbol,795,y,24,CORAL if symbol=="heart" else LIME)
	label(824,y-10,title,18,MILK,1)
	label(824,y+14,source,14,MUTED,0,165)
	label(982,y,value,32,MILK if available else MUTED,1,128,RIGHT)
	label(1122,y+5,unit,15,MUTED)

func devices():
	header("Devices")
	var sensors = app.sensors
	panel(Rect2(60,117,662,543),DECK,20,EDGE)
	icon("bluetooth",103,163,27,SKY)
	label(128,162,"Bluetooth",24,MILK,1)
	button(Rect2(481,138,212,48),"scan","Scanning…" if sensors.scanning else "Scan again","search")
	device_slot("trainer",228)
	device_slot("hr",391)
	label(90,545,sensors.message,15,MUTED,0,604)
	draw_line(Vector2(90,573),Vector2(692,573),EDGE)
	label(90,601,"Resistance stays manual until you enable ERG in Ride setup.",17,MUTED)
	label(90,627,"FTMS target power available." if sensors.resistance.available else "Power targets can also be followed manually.",17,LIME if sensors.resistance.available else MUTED)
	panel(Rect2(753,117,467,356),DECK,20,EDGE)
	label(783,162,"Live readings",23,MILK,1)
	for y in [198,286,374]:
		draw_line(Vector2(783,y),Vector2(1190,y),EDGE)
	measurement(242,"Power","bolt","power_w","W")
	measurement(330,"Cadence","cadence","cadence_rpm","rpm")
	measurement(418,"Heart rate","heart","heart_rate_bpm","bpm")
	if app.sample.has("power_w"):
		button(Rect2(753,509,467,66),"choose","Ride setup","peaks","primary",21,true)
	else:
		label(753,542,"Wait for a power reading to start.",18,MUTED,0,467,CENTER)
	button(Rect2(753,593,467,66),"demo","Try the demo","play","",20,true)
