extends "res://ui/widgets.gd"

const Workout = preload("res://workout.gd")
const BOARD = Color("092226f3")
const MODES := ["training","freeride","gpx"]
const TITLES := ["Training","Freeride","GPX"]
const DETAILS := ["Gradual changes between random targets every minute.","Small random steps every 12 seconds.","30 seconds of effort followed by 60 seconds of recovery."]

func header(title: String):
	button(Rect2(60,34,48,48),"back","","back")
	label(130,58,title,37,MILK,1)
	button(Rect2(1110,34,48,48),"help","","help")
	button(Rect2(1172,34,48,48),"full","","full")

func stepper(x: float, y: float, w: float, key: String, value: String):
	button(Rect2(x,y-20,40,40),key+"_less","","minus")
	label(x+40,y,value,19,MILK,1,w-80,CENTER)
	button(Rect2(x+w-40,y-20,40,40),key+"_more","","plus")

func setup():
	header("Ride setup")
	if app.demo:
		badge(406,42)
	button(Rect2(688,34,213,48),"ftp","FTP   ·   "+(str(app.ftp)+" W" if app.ftp_set else "Set manually"),"bolt")
	button(Rect2(913,34,169,48),"ftp_test","FTP test","time","selected" if app.mode=="ftp_test" else "")
	for i in 3:
		button(Rect2(60+226*i,110,214,56),"mode:"+MODES[i],TITLES[i],["meter","route","peaks"][i],"selected" if app.mode==MODES[i] else "",19)
	panel(Rect2(60,181,666,484),DECK,22,EDGE)
	match app.mode:
		"training": training()
		"freeride": freeride()
		"gpx": course()
		"ftp_test": test_plan()
	if app.mode!="ftp_test":
		draw_line(Vector2(90,580),Vector2(696,580),EDGE)
		label(92,618,"Intensity",19,MILK,1)
		stepper(197,618,181,"intensity",str(app.intensity)+"%")
		label(392,618,("%d W FTP" % app.ftp) if app.ftp_set else "Preview FTP · 200 W",17,MUTED,0,300,RIGHT)
	setup_options()

func setup_options():
	panel(Rect2(750,110,470,555),DECK,22,EDGE)
	label(778,147,"Ride view",19,MILK,1)
	for i in 3:
		button(Rect2(777+i*142,173,133,47),"view"+str(i),VIEWS[i],"","selected" if i==app.view else "",16)
	label(778,264,"Rider + bike",18)
	button(Rect2(1006,243,42,42),"lighter","","minus")
	label(1048,264,str(app.mass)+" kg",18,MILK,1,102,CENTER)
	button(Rect2(1150,243,42,42),"heavier","","plus")
	label(778,321,"Field of view",18)
	label(1100,321,str(app.fov)+"°",18,LIME,1,92,RIGHT)
	slider(Rect2(786,339,398,33),"fov",(app.fov-60)/50.0)
	button(Rect2(777,387,415,44),"low","Reduce scenery detail","check" if app.low else "peaks","selected" if app.low else "")
	draw_line(Vector2(778,452),Vector2(1192,452),EDGE)
	var testing: bool = app.mode=="ftp_test"
	if testing:
		label(778,495,"Self-paced   ·   ERG off",19,LIME,1)
		label(778,539,"Set resistance manually throughout the test.",16,MUTED)
	elif app.demo:
		button(Rect2(777,471,415,47),"control","Follow targets   ·   "+("On" if app.follow_demo else "Off"),"bolt","selected" if app.follow_demo else "")
		label(778,546,"Demo only. Use the power slider to take over.",16,MUTED)
	else:
		var control = app.sensors.resistance
		var text := "Trainer control   ·   "+("ERG on" if control.enabled else "Off")
		var hint := "ERG adjusts resistance up to %d W. R turns it off." % app.ceiling
		if not control.available:
			hint = "Read-only ride. FTMS target power is unavailable."
		elif not app.ftp_set:
			hint = "Set your FTP to enable automatic resistance."
		button(Rect2(777,471,415,47),"control",text,"bolt","selected" if control.enabled else "")
		label(778,545,hint,15,MUTED,0,415)
	button(Rect2(777,582,415,59),"start","Start FTP test" if testing else "Start ride","play","primary",21,true)

func power_graph(rect: Rect2, values: Array, selected := -1):
	var total := 0.0
	var max_w := 1.0
	for pair in values:
		total += pair[0]
		max_w = maxf(max_w,pair[1])
	var x := rect.position.x
	for i in 3:
		var y := rect.position.y+i*rect.size.y/3.0
		draw_line(Vector2(x,y),Vector2(rect.end.x,y),EDGE)
	for i in values.size():
		var pair: Array = values[i]
		var width: float = rect.size.x*pair[0]/total
		var h: float = rect.size.y*pair[1]/max_w
		var color := LIME if pair[1]>=80 else SKY
		if selected>=0:
			color = LIME if i==selected else Color(SKY,0.44)
		draw_rect(Rect2(x,rect.end.y-h,maxf(1,width-2),h),Color(color,0.25 if i!=selected else 0.7))
		draw_rect(Rect2(x,rect.end.y-h,maxf(1,width-2),3),color)
		if width>62 and app.mode!="ftp_test":
			label(x,rect.end.y-h-15,"%d W"%roundi(pair[1]*app.ftp/100.0),14,MILK,1,width,CENTER)
		x += width

func training():
	label(90,220,"Power intervals",24,MILK,1)
	label(520,220,duration(app.workout.duration),19,LIME,1,176,RIGHT)
	var choices := Workout.plans("training")
	var index: int = app.plans.training
	for i in 4:
		button(Rect2(90+(i%2)*309,255+floori(i/2.0)*62,296,49),"plan:"+str(i),choices[i],"","selected" if index==i else "")
	var blocks: Array = app.custom if index==3 else Workout.intervals(index)
	var preview := []
	for pair in blocks:
		preview.append([pair[0],roundi(pair[1]*app.intensity/100.0)])
	power_graph(Rect2(90,414,605,75),preview)
	label(90,534,"%d blocks   ·   Timed ride"%blocks.size(),17,MUTED)
	button(Rect2(439,509,257,49),"edit","Edit custom intervals","meter")

func freeride():
	label(90,220,"Random power targets",24,MILK,1)
	button(Rect2(536,199,160,43),"reroll","New pattern","repeat")
	var index: int = app.plans.freeride
	for i in 3:
		button(Rect2(90+i*205,261,195,53),"plan:"+str(i),Workout.plans("freeride")[i],"","selected" if i==index else "")
	label(90,345,DETAILS[index],17,MUTED)
	var preview := []
	var high := 0
	var low := 9999
	for i in 60:
		var level: Dictionary = app.workout.info(i*5,0)
		preview.append([5,level.percent])
		high = maxi(high,level.target_w)
		low = mini(low,level.target_w)
	power_graph(Rect2(90,393,605,105),preview)
	label(90,534,"First 5 min",17,MUTED)
	label(190,534,"%d–%d W"%[low,high],18,LIME,1,136)
	label(330,534,"Ride length",17,MUTED)
	var minutes: int = app.FREERIDE_MINUTES[app.freeride_length]
	var length := "4 km" if minutes==0 else ("Until stopped" if minutes<0 else "%d min"%minutes)
	stepper(444,534,252,"length",length)

func course():
	var route = app.route
	label(90,222,route.title,25,MILK,1,389)
	button(Rect2(494,200,201,47),"gpx","Load GPX","file","selected")
	field(92,272,"DISTANCE",decimal(route.length/1000,2)+" km","route")
	field(296,272,"ELEVATION GAIN",decimal(route.ascent,0)+" m","hill")
	field(519,272,"FINISH",decimal(route.height(route.length),0)+" m","flag")
	chart(Rect2(92,355,598,97))
	var flat: Dictionary = app.workout.info(0,0)
	var uphill: Dictionary = app.workout.info(0,0.06)
	label(90,486,"Flat   ·   %d W         +6%% grade   ·   %d W"%[flat.target_w,uphill.target_w],18,LIME,1)
	if route.imported:
		button(Rect2(90,515,209,46),"builtin","Use Pine Pass","peaks")
	else:
		label(90,541,"Load a local track or try the built-in profile.",17,MUTED)

func test_plan():
	label(90,227,"20-minute FTP test",28,MILK,1)
	label(92,272,"Ride at your own pace. The trainer stays in manual mode.",18,MUTED)
	power_graph(Rect2(92,337,598,72),[[300,50],[1200,100]])
	label(92,447,"5 min warm-up",17,SKY,1)
	label(245,447,"20 min sustained effort",17,LIME,1)
	label(92,493,"The estimate uses 95% of your average power during the effort.",17,MUTED)
	label(92,527,"Pausing the measured effort invalidates the result.",17,MUTED)
	label(92,611,"Demo results cannot be saved." if app.demo else "Review the result before updating your FTP.",18,LIME,1)

func intervals():
	header("Custom intervals")
	panel(Rect2(173,125,934,516),DECK,22,EDGE)
	var index: int = app.custom_index
	var block: Array = app.custom[index]
	label(209,171,"Block %d of %d"%[index+1,app.custom.size()],23,MILK,1)
	button(Rect2(425,148,45,43),"block_prev","","back")
	button(Rect2(483,148,45,43),"block_next","","next")
	label(724,171,"Total time   ·   "+duration(app.workout.duration),19,LIME,1,345,RIGHT)
	var preview := []
	for pair in app.custom:
		preview.append([pair[0],roundi(pair[1]*app.intensity/100.0)])
	power_graph(Rect2(210,247,860,91),preview,index)
	label(210,393,"Duration",18,MUTED)
	stepper(210,451,228,"time",duration(block[0]).trim_prefix("00:"))
	label(500,393,"Power (% FTP)",18,MUTED)
	stepper(500,451,217,"level",str(block[1])+"%")
	label(794,393,"At %d%% intensity"%app.intensity,18,MUTED)
	var power := roundi(app.ftp*roundi(block[1]*app.intensity/100.0)/100.0)
	label(794,451,"%d W"%power,31,LIME,1)
	if app.custom.size()<40:
		button(Rect2(210,540,184,55),"block_add","Add block","plus")
	if app.custom.size()>1:
		button(Rect2(410,540,170,55),"block_remove","Remove","minus","danger")
	button(Rect2(793,540,277,55),"back","Done","check","primary",19)

func ftp_panel():
	panel(Rect2(330,102,620,516),DECK,22,EDGE)
	label(372,160,"Functional threshold power",27,MILK,1)
	button(Rect2(866,134,45,45),"back","","close")
	label(372,212,"Type your FTP in watts or adjust it with the buttons.",17,MUTED)
	label(372,280,"FTP",21,MILK,1)
	stepper(612,280,292,"ftp",app.draft_ftp+" W")
	draw_line(Vector2(372,326),Vector2(906,326),EDGE)
	label(372,374,"ERG power limit",20,MILK,1)
	stepper(612,374,292,"limit",str(app.draft_limit)+" W")
	label(372,431,"This limit caps automatic resistance in all three modes.",17,MUTED)
	button(Rect2(372,502,246,61),"ftp_test","Take FTP test","time")
	button(Rect2(637,502,268,61),"save_ftp","Save FTP","check","primary",20)
	if app.notice:
		label(372,588,app.notice,15,CORAL,0,532)

func workout_banner(meter: bool):
	var info: Dictionary = app.goal()
	var y := 419 if meter else 151
	var testing: bool = app.mode=="ftp_test"
	var text: String = info.label
	if info.remaining:
		text += "   ·   "+duration(info.remaining).trim_prefix("00:")
	var status := ""
	if testing:
		var seconds := floori(app.ride.active)-300
		status = "Self-paced" if seconds<=0 else "Avg  %d W" % roundi(app.effort_sum/seconds)
		if app.test_interrupted:
			status = "Test interrupted"
	else:
		var target: int = info.target_w
		if not app.demo and app.sensors.resistance.enabled:
			target = mini(target,mini(app.ceiling,app.sensors.resistance.maximum))
		text += "   ·   Target  %d W" % target
		status = ("Auto demo" if app.follow_demo else "Manual demo") if app.demo else app.sensors.resistance.description()
	panel(Rect2(330,y,615,54),BOARD,14)
	label(350,y+26,text,17,MILK,1,380)
	label(722,y+26,status,16,LIME,1,202,RIGHT)
	if info.remaining:
		draw_line(Vector2(345,y+51),Vector2(345+585*info.progress,y+51),LIME,3)
	if not app.demo:
		var control = app.sensors.resistance
		if control.enabled:
			button(Rect2(35,y+4,191,43),"disarm","Turn ERG off   ·   R","close","danger",15)
		if control.warning:
			panel(Rect2(330,y+61,615,36),BOARD,10)
			label(346,y+79,control.warning,15,CORAL,0,585,CENTER)
