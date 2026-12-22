# vbr

**vbr is 100% vibe-coded.**

vbr keeps your power, heart rate and cadence in a corner of the screen while you watch a film or series. Connect a Bluetooth trainer, a heart rate monitor or both. The always-on-top widget runs locally on Linux, Windows and macOS.

[Start a ride](#start-a-ride) · [Tested devices](#tested-devices) · [Ramp test](#ramp-test) · [FTP test](#ftp-test) · [Workouts](#workouts) · [Strava](#connect-strava) · [Run from source](#run-from-source)

![Big Buck Bunny in fullscreen with the vbr card showing 130 W and a countdown to 220 W in three seconds](docs/screenshots/fullscreen-training-card.png)

In **Training**, a five-second countdown shows the next power target in the center of the screen. In **Open ride**, only the corner widget appears. Select a screenshot to see it at full size.

| Open ride · Card | Open ride · Compact strip | Training · Compact strip |
| --- | --- | --- |
| [![Open ride with the full metrics card in the upper right](docs/screenshots/fullscreen-open-card.png)](docs/screenshots/fullscreen-open-card.png) | [![Open ride with a single row of metrics above the film](docs/screenshots/fullscreen-open-strip.png)](docs/screenshots/fullscreen-open-strip.png) | [![Training with the compact strip and a countdown to 220 W](docs/screenshots/fullscreen-training-strip.png)](docs/screenshots/fullscreen-training-strip.png) |

The screenshots use simulated readings. The fullscreen examples show vbr over [Big Buck Bunny](https://bbb3d.renderfarming.net/) © 2008 Blender Foundation, Sunflower version © 2013 Janus B. Kristensen ([CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)). The playback controls belong to the video player.

## Start a ride

Extract the entire archive for your platform. Run `vbr` on Linux, `vbr.exe` on Windows or `vbr.app` on macOS. Keep the accompanying files together. The Windows build is unsigned. The macOS build has an ad hoc signature and is not notarized.

On first launch, **Ride setup** opens with **Open ride** and **Card** selected. Choose **Try demo** to see the widget immediately without sensors or recording. You can [connect Strava](#connect-strava) from the top bar before pairing any devices.

![First launch of Ride setup with no sensors connected, Scan and Try demo available, and a preview of the Card layout](docs/screenshots/first-launch.png)

1. To record a ride, turn on Bluetooth, wake your sensors and choose **Scan**.
2. Select **Connect** for each device. If several are available, use **Choose…** to pick one by its [Bluetooth name](#tested-devices).
3. Choose **Card** or **Compact strip**. **Start ride** becomes available when the trainer reports power. With only a heart rate monitor, choose **Open ride** with a time limit or **Until stopped**, then **Start with heart rate**.
4. Drag the widget by its background. Double-click the background or use the layout button to switch views. The pause button stops the ride timer. Play resumes it.
5. Right-click the widget or click **…** for **Position**, **Size**, **Opacity**, **Devices** or **Finish ride**. Position, size, layout and opacity carry over to the next launch. Opening **Devices** pauses recording.
6. The summary shows how the ride ended. Choose **Ride again** for the same plan and goal from zero, or **Ride setup** to change them. Recorded rides have FIT, JPG and Strava options.

**Try demo** disconnects any paired devices and runs locally. Use **… → Set demo power…** to choose watts, including zero, or **Follow targets** to return to the plan. **End preview** shows the demo summary. Demo sessions never create activity logs, images or FIT files and have no upload option.

| Device selection | Ride summary |
| --- | --- |
| ![Device selection and layout](docs/screenshots/devices.png) | ![Ride summary and export options](docs/screenshots/summary.png) |

The widget asks the desktop to stay above other windows without taking keyboard focus. On X11 it bypasses window tiling and raises itself over fullscreen video. Window placement, transparency and fullscreen behavior can depend on the desktop compositor. If your video player uses exclusive fullscreen or a separate desktop space, try windowed or borderless playback.

## Tested devices

These devices were used for Bluetooth testing on Linux.

| Device | Name in the scan | Tested on hardware |
| --- | --- | --- |
| Elite Direto XR-T smart trainer | `DIRETO XR` | FTMS and Cycling Power subscriptions, including a 0 W reading at rest |
| Garmin HRM-Dual chest strap | `HRM-Dual` | Direct Bluetooth connection to the strap for heart rate |

For other models, vbr looks for trainers advertising the Bluetooth Fitness Machine Service (FTMS) or Cycling Power Service and monitors advertising the Heart Rate Service. [ERG control](#power-and-trainer-control) also requires FTMS target power support.

## Readings and connection loss

Power is measured in watts, heart rate in beats per minute and cadence in revolutions per minute. A dash means no fresh reading. Zero watts is valid. The card adds average power, distance and speed. When the trainer has no speed reading, vbr estimates speed from power, grade and combined rider and bike mass, marked with ≈.

| Card | Compact strip |
| --- | --- |
| ![Live cycling widget with power, heart rate, cadence, timer, speed, distance and average power](docs/screenshots/widget.png) | ![Compact strip with timer, watts, heart rate and cadence](docs/screenshots/strip.png) |

The strap takes priority over trainer heart rate. Trainer readings expire after 5 seconds and strap readings after 10. A missing strap does not pause a ride with fresh trainer power. Losing the required signal pauses recording and releases ERG. The app tries to reconnect to the selected device. Resume manually when the signal returns. Disconnect a device to stop retrying. If a scan is empty, check device permissions and close other apps using the sensors.

## Ride modes and limits

Choose the mode in **Ride setup**. Use **Ride length** for Open ride and Freeride, or **Stop early** for Training and GPX. Pick one goal and choose **Apply**. **Cancel** or Esc keeps the previous choice.

- **Distance** accepts kilometres with a comma or a point and up to three decimal places. For example, `12,5` and `12.5` both mean 12,500 metres. On Pine Pass that is three full laps and another 500 metres.
- **Time** accepts whole minutes. With a 37-minute goal, a five-minute pause leaves the target at 37 minutes of riding. Automatic pauses also stop the timer and the current block.
- You can type a value or use a preset. Tab and Shift+Tab move between controls. Enter confirms a valid value. Open ride and Freeride remember their own goals.

| Mode | How the ride ends |
| --- | --- |
| Open ride | **Until stopped** by default. Choose time or distance for an automatic finish. Heart rate alone supports timed and open sessions. |
| Freeride | One 4 km lap of Pine Pass by default. For **Distance**, **Time** or **Until stopped**, the profile repeats and distance and elevation accumulate. Choose Smooth hills, Rolling walk or Surges for changing power targets. |
| Training | The last block ends the workout. With **Stop early**, the first of the workout finish and the chosen limit ends the ride. A short ride may skip the cooldown. |
| GPX course | Choose a local GPX track with elevations, up to 32 MiB, or ride Pine Pass. The route ends once, even when the time or distance limit is longer. The target starts at 65% FTP and changes by 5 percentage points per 1% grade, bounded to 30–120% before intensity scaling. |
| [FTP test](#ftp-test) | A 5-minute warm-up and a 20-minute self-paced effort with manual resistance. The test stops automatically after 25 minutes. |
| [Ramp test (ERG)](#ramp-test) | The trainer controls resistance. After 5 minutes at 80 W the target starts at 100 W and rises by 20 W each minute. |

An exact tie counts as completing the workout or route. Switching the mode, plan or course clears **Stop early**. The widget shows the current block, its countdown, the next target and the remaining ride goal. A manual finish has its own summary. FIT and JPG reflect only the completed part of the ride.

![Training card showing the current interval, next target and time left until an early stop](docs/screenshots/training.png)

In **Training**, a five-second countdown appears in the center of the widget’s screen before each interval change. It shows the next target in watts and lets clicks pass through to the video. Pausing hides the countdown until you resume. It disappears when the new block starts.

![Three seconds until the next target of 220 W](docs/screenshots/countdown.png)

## Ramp test

Select **Ride setup → Ramp test (ERG)**. Connect a trainer with FTMS target power support. No saved FTP is needed. Intensity settings do not affect this test.

1. **Trainer limit · Automatic** uses the trainer's range and any known speed-dependent ratings for this test only. You can choose **Personal limit** instead. Check the displayed ceiling, tick **Allow ERG** and choose **Start ramp test**. The checkbox resets for each test.
2. Start pedaling. Timing begins after the trainer confirms control. Warm up for 5 minutes with an 80 W target. The ramp begins at 100 W and increases by 20 W every minute. A countdown shows the next target five seconds ahead.
3. When you cannot hold the target, stop pedaling or click the **red stop button** in the widget. The test automatically ends after 1.5 seconds at zero power or below 35 rpm, or 10 consecutive seconds below 90% of a ramp target. vbr requests an ERG reset when the test ends.
4. vbr estimates FTP as 75% of the best continuous 60 seconds of measured power after warm-up. A partial final step counts toward that window. For example, 320 W gives 240 W FTP. Choose **Use estimated FTP** to save the result.

The test needs at least one full minute after warm-up. Loss of power data, loss of ERG, switching ERG off or completing the last available step ends the test without an estimate. A ramp test cannot be paused or resumed. **Try demo** simulates the targets without controlling a trainer or saving a result.

| Start the ramp | Share the result |
| --- | --- |
| ![Ramp test setup with automatic trainer limits](docs/screenshots/ramp-setup.png) | ![Simulated ramp test with a 320 W best minute and 240 W estimated FTP](docs/screenshots/ramp-card.png) |

## FTP test

Already know your functional threshold power (FTP)? Enter it in **Ride setup → Options → FTP** and choose **Apply**. To estimate it from a ride, connect a trainer that reports power and select **Ride mode → FTP test**. You can start without a saved FTP. ERG stays off throughout the test.

1. **Warm up for 5 minutes.** The widget counts down to the effort. Warm-up power stays out of the estimate.
2. **Ride for 20 minutes** at the highest steady power you can sustain for the full effort. Adjust resistance manually. **Effort avg** tracks this part of the test, including coasting at 0 W. The card's **Avg** covers the whole ride.
3. **Review the result.** At 25 minutes, vbr takes 95% of the unrounded effort average and rounds to the nearest watt. For example, 250 W gives an estimated FTP of 238 W. Choose **Use estimated FTP** to save it for future rides.

Pausing during the 20-minute effort, including an automatic pause after losing power readings, invalidates the estimate. Ending early also leaves you without a result. Choose **Ride again** to restart. A demo never updates your FTP.

| Before the test | JPG for sharing |
| --- | --- |
| ![FTP test instructions and widget preview with a simulated Direto XR-T](docs/screenshots/ftp-setup.png) | ![Sample FTP card showing 238 W, with the five-minute warm-up in grey and the 20-minute effort in green](docs/screenshots/ftp-card.png) |

## Workouts

Open **Training → Workouts**. **Built-in** includes Tempo, Threshold and Short intervals plus twelve more plans. Filter by duration or choose **All** for every length. Click a block in the profile to inspect its power. Choose **Use workout**, then **Start ride** with a trainer or **Try demo** without one.

| Length | Easy | Moderate | Hard |
| --- | --- | --- | --- |
| 20 min | Easy spin | Tempo pairs | Short surges |
| 30 min | Steady base | Tempo pyramid | One-minute efforts |
| 40 min | Rolling endurance | Tempo triples | Threshold repeats |
| 60 min | Long base | Long tempo | Over-unders |

![Built-in workouts filtered to 30 minutes and the Tempo pyramid profile](docs/screenshots/workouts.png)

### Build Środowe tempo from scratch

1. Choose **Training → + New workout** or **Workouts → My workouts → + New workout**. Enter `Środowe tempo` as the name.
2. Use **+ Add block** three times. Add **Warm-up** for 5 minutes at 50% FTP, **Work** for 4 minutes at 85% and **Recovery** for 1 minute at 55%.
3. Select block 2. Open **Repeat series…**, choose blocks 2 through 3 and set **Total repetitions** to 3. This includes the original pair. Check the preview and choose **Apply series**.
4. Add **Cool-down** for 5 minutes at 45%. Check for 8 blocks and 25 minutes. With 200 W FTP and 100% intensity the first three targets are 100, 170 and 110 W.
5. Choose **Save**. The plan appears under **My workouts → All** even if you started in a different filter. Choose **Use workout** when ready. You can reopen and edit the plan later.

![The eight blocks of Środowe tempo in the workout editor](docs/screenshots/editor.png)

Each workout holds 1–40 blocks of 15–3,600 seconds at 20–180% FTP. Select a row or a bar to edit, move, duplicate or remove that block. Repeated blocks can be edited independently. **Make a copy** opens a draft of a built-in or personal plan. Change its name or blocks, then save. **Save as copy** keeps the original personal plan. A name conflict offers an editable suggestion. **Cancel** discards a draft after confirmation. **Delete** is available only for personal plans.

### Power and trainer control

In **Options**, set your FTP, intensity, combined rider and bike mass, and personal ERG limit. Without a saved FTP, previews and targets use 200 W. The preview and ride round the adjusted percentage first and then round watts. For example, 110% at 95% intensity becomes 105%, or 252 W at 240 W FTP. Changing these settings leaves saved blocks intact.

Trainer control needs a saved FTP and a compatible FTMS trainer in Training, Freeride or GPX. Check **Allow trainer control (ERG)** for that ride. The widget shows the workout target separately from the ERG command. The first request is at most 60 W and subsequent requests ramp up within the configured ceiling and the device range. A 250 W ceiling keeps a 252 W target at or below 250 W on the trainer.

vbr recognizes **DIRETO XR** and **DIRETO XR-T** automatically. The device panel shows the [Elite Direto XR-T power ratings](https://www.elite-it.com/uploads/product/catalog_box_cta_file_en/189/DIRETO_XR-T_25_EN.pdf#page=5) of **1,100 W at 20 km/h** and **2,300 W at 40 km/h**. There is nothing to enter. Your personal ERG limit still defaults to 250 W and can be set from 50 to 800 W.

For the hardware ceiling, vbr interpolates linearly between the two ratings using fresh speed from the trainer. It uses the lower reference for slower or missing readings and the upper reference above 40 km/h. Actual available resistance can be lower, particularly at low speeds. vbr always enforces the FTMS range. Only the [automatic ramp test](#ramp-test) can exceed your saved personal limit with your explicit approval.

To turn ERG off, open **…** and choose **Turn off ERG** or press **R** while the menu is open. The shortcut leaves the video player's keys alone when the menu is closed. Pausing, signal loss and ending a ride disarm control. To re-enable it after resuming, use **… → Enable ERG**. Check the trainer if vbr cannot confirm a reset.

## Files and Strava

Real sessions write local JSONL files in `rides/` under the vbr application data directory. This is normally `~/.local/share/vbr` on Linux, `%APPDATA%\vbr` on Windows and `~/Library/Application Support/vbr` on macOS. Set `VBR_DATA_DIR` to use another directory. The data folder also contains the following files.

- `widget.json` stores the display settings, FTP, ERG limit, intensity, ride goals and selected workout ID. On first use vbr reads compatible settings from `settings.cfg`, with fallbacks for the older Mountain Pass and Przełęcz profiles. The old files stay intact.
- `workouts.json` holds personal plans. On first use the legacy **Custom** blocks or their defaults are imported once. Deleting Custom leaves it deleted. The app verifies a temporary file before replacing this library. If it reports damaged data, back up the file before repairing it. Built-in plans remain available offline.
- `summaries/` holds local JPG summaries of recorded rides. Use **Save JPG** to keep a copy elsewhere. Personal plans appear as **Custom workout** on the image. Images omit heart rate and GPS data.

Ride logs include available sensor readings, including heart rate. FIT export and upload omit heart rate unless you check **Include heart rate**. Neither includes GPS coordinates or Bluetooth IDs. FIT uses cycling with the virtual activity subtype.

### Connect Strava

Open **Ride setup → Strava** next to **Options**, even before your first ride. The connection is optional. vbr works offline.

![Strava settings with a link to the API dashboard and the Client ID field](docs/screenshots/strava-settings.png)

1. Choose **Open Strava API settings** to find your Client ID and Client Secret. If you need a new API application, follow [Strava’s setup instructions](https://developers.strava.com/docs/getting-started/) and use `127.0.0.1` as the callback domain.
2. Enter your Client ID and choose **Create sign-in link**. Copy the authorization link into your browser and approve activity uploads.
3. Copy the entire return URL from the address bar even though the page fails to load. Paste it and the Client Secret into vbr and choose **Authorize**. Linux users can select **Remember on this computer** to save access with `systemd-creds`. Otherwise access lasts until you quit.

After a recorded ride, choose **Upload to Strava… → Upload now** to send the FIT file and request a private virtual ride. You can also authorize from the summary. Verify the activity and visibility on Strava. While the dialog is open, vbr checks processing status up to five times at two-second intervals. If processing takes longer, choose **Check status**. If the result is uncertain, check your activities before retrying. **Ride setup → Strava → Forget access** clears local credentials.

### Add a ride card to Strava

When Strava returns the activity ID, vbr asks **Add your ride card?** Choose **No, thanks** to finish, or **Yes, open editor** to open that ride in your browser. Drag the JPG from the floating vbr window into **Media** and select **Save** on Strava before closing the card.

| After the FIT upload | Drag the card into the editor |
| --- | --- |
| ![Optional prompt to open the uploaded activity in Strava](docs/screenshots/strava-prompt.png) | ![Floating window with a draggable JPG preview and a Copy file path button](docs/screenshots/strava-card.png) |

If dragging is unavailable, choose **Copy file path**, click **Media** on Strava and paste the path into the file picker. Closing the card removes the temporary copy. The original stays in `summaries/`. You can also [add the saved JPG later](https://support.strava.com/en-us/articles/15401859-how-do-i-add-videos-and-photos-to-my-activity).

## Run from source

vbr uses Python and Qt Widgets. Use Python 3.13 and a virtual environment. On Windows replace `.venv/bin/python` with `.venv\Scripts\python.exe`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
```

Run `.venv/bin/python main.py --demo` to open the widget directly with simulated readings and no saved ride limit. Linux Bluetooth uses BlueZ. Qt needs the desktop platform libraries for X11 or Wayland.

## Test and package

```sh
.venv/bin/python tools/check.py
.venv/bin/python tools/build.py
.venv/bin/python tools/check.py --package
```

The test suite uses simulated devices and mocked Strava requests. The package check unpacks the archive, runs an isolated GUI session using synthetic readings, starts all twelve bundled workouts, checks the widget screenshot and JPG summary, and decodes a FIT export with CRC validation. The separate `tests/erg_hardware.py` utility sends a real trainer command with explicit confirmation and is excluded from automatic tests.

Build on the target operating system. Local builds, pull requests, pushes to `main` and manual workflow runs use the development version in [vbr/VERSION](vbr/VERSION).

## Publish a release

Push a stable tag in the form `vMAJOR.MINOR.PATCH` on the commit you want to ship. For example, to publish version `0.1.0` from the current commit, run

```sh
git tag v0.1.0
git push origin v0.1.0
```

[Desktop builds](.github/workflows/release.yml) takes the version directly from the tag. No version file edit is needed. It builds Linux x86-64, Windows x86-64 and macOS for Apple silicon and Intel. Each runner unpacks its archive, runs the app offline and verifies its version. After all four pass, GitHub Releases publishes **vbr 0.1.0** with release notes, four versioned archives such as `vbr-0.1.0-Linux-x86_64.tar.gz` and `SHA256SUMS`. Other workflow runs only produce test artifacts.

## License

vbr source is under the [MIT license](LICENSE). Lato uses the [SIL Open Font License](vbr/assets/OFL.txt). The folder-based distribution includes dynamically linked Qt, PySide6 Essentials and Shiboken. Their package metadata and license texts are included alongside the other third-party notices in `licenses/`. See the [Qt source archives](https://download.qt.io/official_releases/qt/) and [Qt for Python sources](https://download.qt.io/official_releases/QtForPython/).
