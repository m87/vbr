extends "res://ui/widgets.gd"

const SETTINGS_URL := "https://www.strava.com/settings/api"
const ACCOUNT_URL := "https://www.strava.com/settings/apps"
var client := preload("res://strava.gd").new()
var screen := ""
var waiting := ""
var ride := ""
var photo
var activity_url := ""
var confirmation := ""
var include_hr := false
var remember := false
var remembered := false
var url := ""
var message := ""
var error := false
var warning := ""
var edits := {}
var next_check := 0
var checks := 0

func _ready():
	super()
	size = Vector2(1280,720)
	hide()
	set_process(false)

func open(ride_id := "", with_hr := false,ride_photo = null):
	ride = ride_id
	photo = ride_photo
	activity_url = ""
	confirmation = ""
	include_hr = with_hr
	remember = false
	message = ""
	warning = ""
	error = false
	next_check = 0
	checks = 0
	show()
	Input.set_default_cursor_shape(Input.CURSOR_ARROW)
	set_process(true)
	display("opening")
	request({"cmd":"open","ride":ride})

func close():
	if waiting:
		return
	clear_controls()
	url = ""
	photo = null
	activity_url = ""
	set_process(false)
	hide()

func _exit_tree():
	client.stop()

func request(command: Dictionary):
	if waiting:
		return
	message = ""
	error = false
	waiting = command.cmd
	for item in get_children():
		if item is Button:
			item.disabled = true
	if not client.send(command):
		handle({"error":"Could not reach the Strava helper."})
	queue_redraw()

func _process(_delta):
	if waiting:
		var response := client.poll()
		if response:
			handle(response)
	elif next_check and Time.get_ticks_msec()>=next_check:
		next_check = 0
		checks += 1
		request({"cmd":"status","ride":ride})

func handle(response: Dictionary):
	var action := waiting
	waiting = ""
	for item in get_children():
		if item is Button:
			item.disabled = false
	if response.has("error"):
		if response.has("screen"):
			display(response.screen)
		elif action=="open":
			display("locked")
		elif action=="status":
			display("pending")
		elif action=="upload":
			display("ready")
		error = true
		message = response.error
		queue_redraw()
		return
	error = false
	message = response.get("message","")
	var page: String = response.screen
	if page=="authorize":
		url = response.url
		copy_url(url,"Sign-in link copied. Paste it into your browser.")
	else:
		url = ""
	if page=="ready":
		remembered = response.get("remembered",false)
		warning = response.get("warning","")
	if page=="pending" and checks<10:
		next_check = Time.get_ticks_msec()+2000
	if page=="done":
		confirmation = message
		message = ""
		activity_url = ""
		var id := str(response.get("activity_id",""))
		if not id.is_empty() and id.length()<=20 and id[0] in "123456789" and id.is_valid_int():
			activity_url = "https://www.strava.com/activities/"+id
	display(page)

func photo_ready():
	if visible and screen=="done":
		display("done")

func prepare_media():
	if activity_url:
		copy_url(activity_url,"Activity link copied. Paste it into your browser.")
	if photo:
		if not photo.available():
			error = true
			message = "Return to the ride summary to save the image again."
		elif OS.shell_show_in_file_manager(photo.path)!=OK:
			error = true
			message = "Could not open the folder. Copy the JPG path from the ride summary."
		queue_redraw()

func copy_url(address: String, feedback: String):
	if DisplayServer.get_name()!="headless":
		DisplayServer.clipboard_set(address)
	error = false
	message = feedback
	queue_redraw()

func clear_controls():
	for item in get_children():
		if item is LineEdit:
			item.clear()
		remove_child(item)
		item.queue_free()
	edits.clear()

func box(fill: Color, edge: Color) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = fill
	style.set_corner_radius_all(10)
	style.set_border_width_all(1)
	style.border_color = edge
	style.content_margin_left = 12
	style.content_margin_right = 12
	return style

func action(rect: Rect2, title: String, callback: Callable, primary := false) -> Button:
	var control := Button.new()
	control.position = rect.position
	control.size = rect.size
	control.text = title
	control.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
	var fg := INK if primary else MILK
	var bg := LIME if primary else TILE
	control.add_theme_font_override("font",fonts[1])
	control.add_theme_font_size_override("font_size",17)
	for state in ["normal","hover","pressed","disabled","focus","hover_pressed"]:
		control.add_theme_color_override("font_"+state+"_color",fg)
		var fill := bg.lightened(0.1) if state=="hover" else bg
		control.add_theme_stylebox_override(state,box(fill,SKY if state=="focus" else EDGE))
	control.add_theme_color_override("font_color",fg)
	if callback.is_valid():
		control.pressed.connect(callback)
	add_child(control)
	return control

func entry(key: String, y: float, placeholder: String, masked := false):
	var edit := LineEdit.new()
	edit.position = Vector2(300,y)
	edit.size = Vector2(680,48)
	edit.secret = masked
	edit.max_length = 2048
	edit.placeholder_text = placeholder
	edit.add_theme_font_override("font",fonts[0])
	edit.add_theme_font_size_override("font_size",18)
	edit.add_theme_color_override("font_color",MILK)
	edit.add_theme_color_override("font_placeholder_color",MUTED)
	edit.add_theme_color_override("caret_color",LIME)
	edit.add_theme_stylebox_override("normal",box(INK,EDGE))
	edit.add_theme_stylebox_override("focus",box(INK,SKY))
	add_child(edit)
	edits[key] = edit

func authorize():
	request({"cmd":"authorize","secret":edits.secret.text,"redirect":edits.redirect.text,"remember":remember})

func display(page: String):
	screen = page
	clear_controls()
	match screen:
		"setup":
			action(Rect2(300,261,236,48),"Copy settings link",func(): copy_url(SETTINGS_URL,"Settings link copied. Paste it into your browser."))
			entry("client",389,"Numeric Client ID")
			action(Rect2(300,467,315,54),"Copy authorization link",func(): request({"cmd":"begin","client_id":edits.client.text}),true)
			edits.client.grab_focus()
		"authorize":
			entry("redirect",303,"Paste the entire address from your browser",true)
			entry("secret",394,"Paste your app's Client Secret",true)
			if OS.get_name()=="Linux":
				var toggle := action(Rect2(300,474,323,50),"Remember on this computer   ·   No",Callable())
				toggle.pressed.connect(func():
					remember = not remember
					toggle.text = "Remember on this computer   ·   "+("Yes" if remember else "No"))
			action(Rect2(640,474,340,50),"Connect to Strava",authorize,true)
			action(Rect2(300,551,162,43),"Start over",func(): open(ride,include_hr,photo))
			action(Rect2(478,551,222,43),"Copy link again",func(): copy_url(url,"Sign-in link copied."))
			edits.redirect.grab_focus()
		"ready":
			action(Rect2(300,470,246,52),"Forget on this computer",func(): request({"cmd":"forget"}))
			if ride:
				action(Rect2(661,470,319,52),"Upload now",func(): request({"cmd":"upload","ride":ride,"include_hr":include_hr}),true)
			else:
				action(Rect2(680,470,300,52),"Copy connected apps link",func(): copy_url(ACCOUNT_URL,"Strava's connected apps link copied."))
		"locked":
			action(Rect2(300,360,240,52),"Forget connection",func(): request({"cmd":"forget"}))
		"pending":
			if not next_check:
				action(Rect2(300,380,245,52),"Check upload status",func(): request({"cmd":"status","ride":ride}),true)
		"done":
			var has_photo: bool = photo!=null and photo.available()
			action(Rect2(300,521,244,52),"Back to summary",close)
			if activity_url or has_photo:
				var button_text := "Copy activity link" if activity_url else "Show JPG in folder"
				if activity_url and has_photo:
					button_text = "Copy link and show JPG"
				action(Rect2(574,521,406,52),button_text,prepare_media,true)
	if screen!="opening":
		action(Rect2(889,87,91,44),"Close",close)
	queue_redraw()

func hint(y: float, text: String, prominent := false):
	label(300,y,text,19 if prominent else 17,MILK if prominent else MUTED,1 if prominent else 0,680)

func _draw():
	draw_rect(Rect2(0,0,1280,720),Color("041315cd"))
	panel(Rect2(250,52,780,616),DECK,23,EDGE)
	var title := "Upload to Strava" if ride else "Strava settings"
	if screen in ["setup","authorize"]:
		title = "Connect to Strava"
	label(300,110,title,33,MILK,1,580)
	draw_line(Vector2(300,145),Vector2(980,145),EDGE)
	match screen:
		"setup":
			hint(185,"1    Open your Strava API settings in a browser",true)
			hint(218,"Use an existing app or register one with a Strava subscription.")
			hint(243,"For a new app, set the authorization callback domain to localhost.")
			hint(360,"2    Enter the Client ID from your API settings",true)
			hint(554,"Connecting your account never uploads a ride.")
		"authorize":
			hint(180,"3    Paste the copied link into your browser and approve uploads.",true)
			hint(213,"The browser will redirect to 127.0.0.1. A page load error is expected.")
			hint(238,"Copy the full address from the address bar and paste it below.")
			hint(277,"Redirect URL",true)
			hint(370,"Client Secret from your Strava API settings",true)
			if OS.get_name()!="Linux":
				hint(504,"Access lasts until you quit the app.")
		"ready":
			icon("check",315,201,30,LIME)
			label(345,201,"Connected to Strava",25,MILK,1)
			hint(245,"Access is saved for your Linux user." if remembered else "Access lasts until you quit the app.")
			if ride:
				hint(293,"Upload as a private Virtual Ride?",true)
				hint(333,"Only You     ·     No GPS     ·     Heart rate "+("included" if include_hr else "excluded"))
				hint(367,"Includes time, power, cadence, virtual distance, speed and elevation.")
				hint(414,"You can add the JPG in Strava after the ride uploads.")
			else:
				hint(310,"Choose Upload to Strava after a trainer ride to share it.",true)
				hint(350,"You approve each upload separately. Demo rides stay offline.")
				hint(397,"Forgetting removes local access. Revoke permission in Strava's connected apps.")
			if warning:
				hint(558,warning)
		"pending":
			hint(228,"Strava received the file and is processing it.",true)
			hint(280,"Checking the status…" if next_check else "Check the status without resending the file.")
		"done":
			icon("check",315,191,30,LIME)
			label(346,191,confirmation,23,MILK,1,628)
			if photo and photo.available() and photo.preview:
				draw_texture_rect(photo.preview,Rect2(300,239,244,244),false)
				label(574,267,"Add your ride image",24,MILK,1)
				label(574,314,"Open the copied link in your browser." if activity_url else "Open the activity on Strava.",18,MUTED)
				label(574,349,"Select the pencil to edit the activity.",18,MUTED)
				label(574,384,"Drag the JPG into Media, then select Save.",18,MUTED)
				label(574,448,"The JPG is saved on this computer.",16,SKY)
			else:
				hint(273,"Check the activity type and visibility on Strava.")
				hint(312,"Add your ride image under Media when you edit the activity.")
				if photo and photo.error:
					hint(365,"Return to the ride summary to retry saving the image.")
		"uncertain":
			hint(220,"Strava did not confirm the upload.",true)
			hint(272,"Check your activities on Strava before trying again.")
			hint(307,"You can still export the ride as a FIT file.")
		"locked":
			hint(208,"Could not access the saved connection.",true)
			hint(257,"You can remove the saved credentials and authorize again.")
	if waiting:
		label(300,628,{"upload":"Uploading privately…","authorize":"Connecting to Strava…","status":"Checking status…"}.get(waiting,"Please wait…"),16,SKY,1,680)
	elif message:
		label(300,628,message,16,CORAL if error else LIME,0,680)
