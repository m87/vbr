# vbr

**vbr is 100% vibe-coded.**

An indoor cycling simulator for Linux, Windows and macOS, built with Godot and Python. Ride with a Bluetooth trainer or try the demo. Riding, GPX import, logging and FIT export work offline. Strava uploads are optional and require your approval for each ride.

[Start riding](#start-the-app) · [Ride modes](#choose-a-ride-mode) · [Strava setup](#optional-strava-connection) · [Run from source](#run-from-source) · [Build locally](#build-a-desktop-package) · [GitHub releases](#github-releases)

## Screenshots

These screenshots follow an 18-minute **Short intervals** workout on Pine Pass with simulated trainer and heart rate data.

![Side view of a cyclist climbing a 5.3% grade on Pine Pass during a 276 W interval](docs/screenshots/side-view.png)

| Ride setup | Rider view |
| --- | --- |
| [![Seven power intervals based on a 240 W FTP with ERG enabled](docs/screenshots/ride-setup.png)](docs/screenshots/ride-setup.png) | [![A winding forest road from the saddle during a recovery interval](docs/screenshots/rider-view.png)](docs/screenshots/rider-view.png) |

| Metrics only | Ride summary |
| --- | --- |
| [![Power, speed, cadence, heart rate and grade above the elevation profile](docs/screenshots/metrics.png)](docs/screenshots/metrics.png) | [![Completed workout with a shareable image, FIT export and optional Strava upload](docs/screenshots/ride-summary.png)](docs/screenshots/ride-summary.png) |

## Start the app

Download the archive for your computer from **Releases** and extract it in full. Each package includes Godot, Python and both helper programs.

| Platform | Archive | Launch |
| --- | --- | --- |
| Linux x86-64 | `vbr-Linux-x86_64.tar.gz` | Open `vbr` in the extracted folder. |
| Windows x64 | `vbr-Windows-x86_64.zip` | Open `vbr.exe` in the extracted folder. |
| Mac with Apple silicon | `vbr-macOS-arm64.zip` | Move `vbr.app` to Applications and open it. |
| Mac with Intel processor | `vbr-macOS-x86_64.zip` | Move `vbr.app` to Applications and open it. |

On Linux and Windows, keep `vbr.pck`, `ble/` and `export_fit/` beside the executable. Windows builds are unsigned. The macOS app has an ad hoc signature and no Apple notarization. Your system may warn you or block launch. The release includes `SHA256SUMS` to check the downloaded files.

Choose **Try the demo**, select a mode and press Space to ride. **Follow targets** simulates the planned power. Use the slider or arrow keys to take over and set 0–500 W. At zero power the bike can coast or accelerate downhill. Demo rides never control equipment or create activities.

The app needs a graphical desktop and OpenGL 3.3. Trainer rides need Bluetooth Low Energy. Grant Bluetooth permission when prompted. On Linux, enable BlueZ and give your user access to the system D-Bus. Demo mode leaves the Bluetooth helper off.

## Ride with a trainer

1. Turn on the trainer. Put on your heart rate strap if you use one. Choose **Ride with a trainer**.
2. Select **Connect** beside your trainer. The Elite Direto XR-T advertises as **DIRETO XR**. Use the arrows to browse multiple devices. Select **Scan again** if needed.
3. Under **Heart rate monitor**, select **Connect** beside **HRM-Dual**. A direct strap reading appears as **Bluetooth monitor** in **Live readings**. Each device has its own **Disconnect** button.
4. Choose **Ride setup** once power appears. **0 W is a valid reading.** A heart rate monitor is optional.
5. Choose a ride mode, set your combined rider and bike weight (default 85 kg) and select a view. For automatic resistance, save your FTP, check the power limit and turn on **Trainer control**. You can also follow targets manually.
6. Choose **Start ride** and pedal. After the finish or **Esc → End ride**, save or upload the ride before leaving the summary.

## Set or test your FTP

Open **FTP** on the home screen or in **Ride setup**. Type your functional threshold power in watts or use the plus and minus buttons. Set the **ERG power limit** and select **Save FTP**. The 200 W preview is only a starting value. Automatic resistance requires a saved FTP.

For an estimate, choose **Take FTP test** on the home screen and connect a trainer, or select **FTP test** in **Ride setup**. Press **Start FTP test**. The first 5 minutes are a warm-up. The next 20 minutes are a continuous effort at your own pace with manual resistance. The screen shows time remaining and average power for that effort. Zero watts counts. A pause during the measured effort, including a pause for signal loss, invalidates the result.

vbr estimates FTP as [95% of the 20-minute average](https://help.trainingpeaks.com/hc/en-us/articles/204071934-How-to-Calculate-Threshold-Values-for-Power-Heart-Rate-or-Pace), rounded to the nearest watt. Choose **Set FTP to … W** in the summary to accept the estimate. Leaving the summary keeps your previous value. Demo results cannot be saved.

## Choose a ride mode


| Mode         | How targets change                                                                                                                                                                                                                                                                                                                                     |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Training** | Choose **Tempo**, **Threshold**, **Short intervals** or **Custom**. Select **Edit custom intervals** to change the duration and percentage of FTP for each block. Add or remove blocks and select **Done**. The editor saves up to 40 blocks of 15 seconds to 60 minutes at 20–180% of FTP. The ride ends when the last block ends.                    |
| **Freeride** | Choose a random pattern below. **New pattern** regenerates it. The chart previews the first five minutes. **Ride length** switches between one 4 km lap, 15, 30, 45, 60, 90 or 120 minutes, and **Until stopped**.                                                                                                                                     |
| **GPX**      | Select **Load GPX** or ride **Pine Pass**. The current virtual grade changes the target. At 100% intensity the base target is 65% of FTP on flat roads, plus 5 percentage points for each 1% of uphill grade or minus 5 points for each 1% downhill. The base range is 30–120% of FTP. With FTP at 200 W, −6%, flat and +6% produce 70, 130 and 190 W. |


Freeride offers three patterns. **Smooth hills** blends random targets of 45–105% of FTP over each minute. **Rolling walk** takes a random step of up to 8 percentage points every 12 seconds within the same range. **Surges** alternates 30 seconds at 95–115% with 60 seconds at 45–60%.

**Intensity** scales targets from 50% to 120% in all three modes. Timed and open-ended rides repeat Pine Pass as needed. The simulated bike moves according to measured power, mass and road grade. GPX uses grade to set a power target in ERG mode. The trainer controls resistance to reach that power.

## Automatic resistance on a compatible FTMS trainer

**Trainer control** starts off. Connecting reads capabilities and measurements. With ERG enabled, positive power and at least 35 rpm when cadence is available, the app requests control after the ride starts. The display shows the target and the last power setting confirmed by the trainer. The main power reading is your actual output.

The default ERG limit is 250 W. You can set it between 50 and 800 W. The limit applies to commands sent to the trainer. On the Direto XR-T, the initial request is at most 60 W and increases by up to 10 W per second, within your limit and the trainer's supported range. Lower targets apply at the next update.

- Press **R** or **Turn ERG off** to stop automatic control. To turn it back on, pause and use the ERG button.
- Pausing requests an FTMS reset. **Resume with ERG** starts a fresh ramp. Ending a ride or quitting also requests a reset when control is active.
- Zero power or cadence below 35 rpm for 1.5 seconds during control switches ERG off. Loss of power data or a disconnect also disarms it. Reconnecting leaves ERG off. The Bluetooth helper requests a reset if it stops receiving updates for five seconds while controlling the trainer.
- If reset fails or the connection is lost before confirmation, the trainer may retain its previous setting. Check the trainer before riding and reconnect before using ERG again. The app cannot guarantee a reset after a broken Bluetooth link or an abrupt process termination.

### Sensor behavior

Power and cadence come from FTMS. Cycling Power supplies fallback power. Five seconds without fresh power pauses the ride. The app retries the selected trainer. Choose **Resume** after power returns. Missing cadence or heart rate never pauses a ride.

The selected Bluetooth strap takes priority. Service discovery can take over a minute on a weak connection. If the strap is slow to connect, give it time or move closer to the Bluetooth adapter. A gap between readings does not disconnect the strap. After ten seconds without a reading, the dashboard falls back to fresh FTMS heart rate or shows a dash. A disconnect or a reported loss of skin contact clears the strap reading immediately. **Check strap contact** means that the monitor reported no usable heart rate. See [Garmin's troubleshooting tips](https://www8.garmin.com/manuals/webhelp/hrm-dual/EN-US/GUID-3EC078D4-D9A8-41F1-A4AE-B07C0D09176E.html).

The app retries a dropped connection independently. **Disconnect** stops retries for the selected device. Direct ANT+ reception is unsupported.

## Routes and controls

Use **Load GPX** for a local file up to 32 MiB with elevation (`ele`) for every track point (`trkpt`). The importer removes duplicates, computes distance within each segment, joins relative elevation changes and smooths the profile. It skips gaps between segments, times and sensor readings. A failed import keeps your previous route. The scenery is original.


| Key                   | Action                                                                             |
| --------------------- | ---------------------------------------------------------------------------------- |
| Space                 | Start, pause or resume                                                             |
| V                     | Switch between Side view, Rider view and Metrics only, including while paused      |
| F11                   | Toggle full screen                                                                 |
| R                     | Turn ERG off during a trainer ride                                                 |
| Esc                   | Pause menu, back or help on the home screen                                        |
| Tab, Shift+Tab, Enter | Move between controls and activate the selected one                                |
| Arrow keys            | Change demo power in 5 W steps, or adjust weight and field of view before starting |


Side view uses stationary scenery and exaggerates the vertical scale. Rider view keeps the horizon level and supports a 60°–110° field of view. **Metrics only** turns off both scenes. **Reduce scenery detail** lowers object count and draw distance.

## Ride summary image

When you finish a trainer ride or choose **End ride**, vbr saves a square 1440 × 1440 JPG and shows a preview in **Ride summary**. Choose **Show JPG** to find it in your file manager, or **Copy JPG path** to paste its location into a file picker. If the file goes missing while the summary is open, use **Save image again**. Saving works offline. Demo rides do not create an image.

The image includes distance, active time, elevation gain, average speed, average and peak power, an elevation profile of the ridden section and a power chart. Bars show measured power over active time, including zero watts. The image excludes heart rate, coordinates, GPX file names and device identifiers. **Include heart rate** applies only to FIT files and Strava activity data.

## Save a FIT activity

In the ride summary, **Include heart rate** defaults to **No** on each ride. Select **Yes** to include available measurements in the next export or upload. **Save FIT file** opens a local save dialog. Use **Show in folder** to find the file. The FIT activity covers the ridden portion only and omits GPS coordinates and sensor identifiers. Heart rate values outside 1–254 bpm are omitted from FIT while other fields are preserved. Demo rides have no export or upload option.

You can [upload a FIT file manually](https://www.strava.com/upload/select) without setting up the API. The in-app help panel also lets you copy this address.

## Optional Strava connection

### Set up your account

1. Open **Strava settings** on the home screen. Choose **Copy settings link** and paste the link in your browser, or go to [My API Application](https://www.strava.com/settings/api).
2. Use your existing personal API application or register one. Set **Authorization Callback Domain** to `localhost` for a new app. [Strava requires a subscription to register an app](https://developers.strava.com/docs/getting-started/). New apps initially work with the owner's account.
3. Enter the numeric **Client ID** in vbr. Choose **Copy authorization link**. Paste it in your browser, sign in to Strava and approve activity uploads. The requested scope is `activity:write`.
4. The browser redirects to `http://127.0.0.1:…/strava/callback`. A connection error is expected because vbr runs no local web server. Copy the full address from the address bar, including its query string, into **Redirect URL**. Use the most recent link. The app verifies the return address, state and permission.
5. Paste your **Client Secret** from Strava's API settings into its masked field in vbr. Keep the secret and redirect URL private. On Linux, you can choose **Remember on this computer** to keep access between sessions. Windows and macOS keep access until you quit. Select **Connect to Strava**. Authorizing alone never uploads a ride.

### Upload a finished trainer ride

1. In **Ride summary**, set **Include heart rate** as desired and select **Upload to Strava**.
2. Review the data and choose **Upload now**. vbr builds a fresh FIT file in memory and requests **Virtual Ride** with **Only You** visibility. The upload includes ride time, power, available cadence, simulated speed, distance and elevation, and optional heart rate. It excludes coordinates, the GPX file and device identifiers.
3. Wait for Strava to finish processing. **Check upload status** checks an existing upload. If the outcome is uncertain, check your Strava activities before uploading manually. The app avoids automatically resending the file.

vbr sends `sport_type=VirtualRide` to the [Strava Uploads API](https://developers.strava.com/docs/uploads/). The FIT session and lap also use `cycling / virtual_activity`. Strava decides the [final classification](https://support.strava.com/en-us/articles/15401857-virtual-trainer-activities-on-strava). Check the sport type on your activity page.

### Add the image on Strava

The [public API](https://developers.strava.com/docs/reference/) has no method to attach an activity photo. The JPG stays on your computer until you add it yourself.

1. After processing, choose **Copy link and show JPG** in vbr. The app copies the activity link and reveals the JPG in your file manager. If Strava returned no activity ID for a duplicate, use **Show JPG in folder** and find the existing ride on Strava.
2. Open the link in your browser and select the pencil to edit the activity.
3. Drag the JPG into **Media** and select **Save**. You can also [choose the image from the file picker](https://support.strava.com/en-us/articles/15401859-how-do-i-add-videos-and-photos-to-my-activity).

### Local data and credentials

vbr stores data in `$XDG_DATA_HOME/vbr` (normally `~/.local/share/vbr`) on Linux, `%APPDATA%\vbr` on Windows and `~/Library/Application Support/vbr` on macOS. On Windows, files inherit the folder's access permissions.

The file `settings.cfg` stores view, graphics detail, weight, field of view, FTP, power limit, intensity, Freeride length and custom blocks. On first use the default profile reads compatible settings from version 1.2 or 1.1. Earlier ride logs and Strava credentials stay in their original folders. Connect Strava again in vbr if needed.

Ride images stay in `summaries/*.jpg`. Local `rides/*.jsonl` files contain UTC samples and ride events. They may contain heart rate even if you exclude it from FIT. To re-export a completed ride, run the exporter with the log path and a new output name, for example `./export_fit/export_fit path/to/ride.jsonl ride.fit` on Linux. Use `.\export_fit\export_fit.exe` on Windows or `vbr.app/Contents/Resources/helpers/export_fit/export_fit` on macOS. Add `--include-hr` for heart rate.

By default, the Strava helper keeps access in memory until you quit. On Linux, if requested, it stores the client credentials and tokens in `strava.cred` using [systemd-creds --user](https://man7.org/linux/man-pages/man1/systemd-creds.1.html). If encryption is unavailable, the connection lasts for the session only. The app refreshes expiring tokens when needed for a request. **Forget on this computer** clears local credentials. To revoke access at Strava, use [My Apps](https://www.strava.com/settings/apps). See [Strava's OAuth guide](https://developers.strava.com/docs/authentication/).

## Run from source

Install Python 3.13 and [Godot 4.7.2 Standard](https://github.com/godotengine/godot-builds/releases/tag/4.7.2-stable). Run the commands from the repository root with `godot` on your PATH or set `GODOT` to the editor executable's absolute path. On macOS this is typically `/Applications/Godot.app/Contents/MacOS/Godot`.

### Linux and macOS

```bash
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
"${GODOT:-godot}" --path game
.venv/bin/python tools/check.py
```

### Windows PowerShell

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($env:GODOT) { & $env:GODOT --path game } else { godot --path game }
.\.venv\Scripts\python.exe tools/check.py
```

Set `VBR_PYTHON` if you run the source with a different interpreter. The demo works without Bluetooth hardware or a Strava account. The automated checks use temporary settings, simulated devices and mocked Strava responses.

## Build a desktop package

Build on the target operating system and CPU using the source setup above. Install the matching Godot export templates in the editor or point `GODOT_TEMPLATE` at `linux_release.x86_64`, `windows_release_x86_64.exe` or `macos.zip` from the official templates. Linux needs shared libpython. macOS needs the Xcode command line tools.

Run both commands with the virtual environment's interpreter. On Windows use `.\.venv\Scripts\python.exe` in place of `.venv/bin/python`.

```bash
.venv/bin/python tools/build.py
.venv/bin/python tools/check.py --package
```

After dependencies are installed, building and testing work offline. The build replaces the generated release folder and archive for this platform in `dist/`. PCKPacker and the official release template package the GDScript app. PyInstaller bundles the BLE helper and the FIT exporter, which also handles optional Strava requests. Private JSON lines over standard streams connect the helpers to the app. The release includes dependency licenses in `licenses/`.

## GitHub releases

The [Desktop builds workflow](.github/workflows/release.yml) runs on pull requests, pushes to `main`, manual runs and pushes of tags starting with `v`. Use **Actions → Desktop builds → Run workflow** to try all four targets without publishing. Each job verifies the Godot downloads against `tools/godot.sha512`, builds a native archive, extracts it and checks startup, both helper processes, a simulated ride and FIT export. The build artifacts remain available for seven days.

To publish a release, commit the version in `game/project.godot` and push the matching tag. For version `1.4`, run these commands on the release commit.

```bash
git tag v1.4
git push origin v1.4
```

Only a matching tag push can publish. After all four builds pass, the release job uses GitHub's built-in token to [create a release](https://cli.github.com/manual/gh_release_create) with the four archives, generated notes and `SHA256SUMS`. No Strava credentials or signing keys are required. The workflow never connects to a trainer or uploads a ride.

## Additional checks

These examples use a Linux shell. The port check also needs Linux desktop tools.


| Command                                                                                                       | Purpose                                                                                                             |
| ------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| `.venv/bin/python tests/packaged.py --window`                                                                 | Synthetic trainer ride, FIT export and screenshots of the Strava setup and review screens                           |
| `.venv/bin/python tests/packaged.py --direto --window`                                                        | One DIRETO XR, temporary test scene, packaged helpers and temporary FIT                                             |
| `.venv/bin/python tests/packaged.py --garmin`                                                                 | One DIRETO XR and one HRM-Dual, independent strap disconnect and temporary FIT with and without heart rate          |
| `VBR_TEST_GARMIN=1 "${GODOT:-godot}" --headless --path game --script ../tests/garmin.gd`                      | Observe one HRM-Dual for 90 seconds after the first reading. Add one DIRETO XR if found. Print counts and gaps only |
| `.venv/bin/python tests/ports.py dist/vbr-Linux-x86_64/vbr --scan --strava`                                   | Check startup, demo, BLE scan, Strava setup and shutdown using X11, xdotool and ss                                  |
| `"${GODOT:-godot}" --path game --script ../tests/window.gd -- "$PWD/build/shots"`                             | Check both views and capture the application window                                                                 |
| `XDG_DATA_HOME="$(mktemp -d)" "${GODOT:-godot}" --path game --script ../tests/photo.gd -- "$PWD/build/shots"` | Render a synthetic interval workout, check the JPG and save preview screenshots                                     |
| `"${GODOT:-godot}" --path game --script ../tests/performance.gd`                                              | Print a benchmark at 1920 × 1080                                                                                    |
| `.venv/bin/python tools/film.py`                                                                              | Record the desktop demo to `dist/vbr.mp4`                                                                           |


For standalone Godot tests on Linux, set `XDG_DATA_HOME` to a temporary directory to isolate test settings. The automated test suite isolates settings on all platforms. It covers the ride modes, FTP calculation, controller and protocol using simulated devices. It never writes to a real trainer. The separate `tests/erg_hardware.py` diagnostic changes physical resistance and requires explicit opt-in on an idle, unoccupied trainer.
