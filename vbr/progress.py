from math import ceil, floor

from .style import elapsed


def distance(metres):
    if 0 < metres < 1000:
        return f"{ceil(metres)} m"
    whole, part = divmod(round(metres), 1000)
    return f"{whole}.{part:03d}".rstrip("0").rstrip(".") + " km"


def completed_distance(metres):
    if metres < 1000:
        return f"{round(metres)} m"
    precision = 3 if round(metres) % 10 else 2
    return f"{round(metres) / 1000:.{precision}f} km"


def duration(seconds):
    if seconds >= 60 and seconds % 60 == 0:
        return f"{int(seconds) // 60} min"
    return elapsed(ceil(seconds))


def goal_name(limit, mode):
    if limit.kind == "time":
        return duration(limit.value)
    if limit.kind == "distance":
        return distance(limit.value)
    return {"lap": "One lap", "open": "Until stopped", "full": "Full workout" if mode == "training" else "Full route"}[limit.kind]


def stop_hint(mode, limit, natural):
    if mode == "training":
        if limit.kind == "full":
            return f"Full workout · {duration(natural)}"
        if limit.kind == "time" and limit.value >= natural:
            return f"The workout ends at {duration(natural)}. No extra time is added."
        return f"Stop at {goal_name(limit, mode)} or the end of the workout, whichever comes first. You may miss the cooldown."
    if mode == "gpx":
        if limit.kind == "full" or (limit.kind == "distance" and limit.value >= natural):
            return f"The route ends at {distance(natural)}. No extra laps."
        return f"Stop at {goal_name(limit, mode)} or the route finish ({distance(natural)}), whichever comes first."
    if mode == "freeride":
        if limit.kind == "lap":
            return "Finish after one 4 km lap of Pine Pass."
        return "Pine Pass repeats every 4 km. Distance and elevation keep adding up."
    return "Ride at your own pace with manual resistance."


def _portion(done, total, unit):
    fraction = min(1.0, done / total)
    percentage = min(99, floor(100 * fraction)) if done < total else 100
    remaining = max(0, total - done)
    if unit == "time":
        left = elapsed(ceil(remaining))
        goal = duration(total)
    else:
        left = distance(ceil(remaining))
        goal = distance(total)
    return f"{goal}  ·  {left} left  ·  {percentage}%"


def ftp_effort_detail(average):
    if average is None:
        return "Effort interrupted  ·  No FTP estimate"
    return f"FTP test  ·  Effort avg {average:.0f} W"


def session_progress(ride):
    if ride.ramp:
        message = "Ramp test  ·  +20 W every minute"
        if ride.ramp.best is not None:
            message = f"Ramp test  ·  Best 60 s   {ride.ramp.best:.0f} W"
        if ride.duration and ride.duration - ride.active <= 60:
            return f"Last step  ·  ERG limit {ride.ramp_limit} W"
        return message
    limit = ride.limit
    if limit.kind == "open":
        if ride.mode == "freeride":
            return f"Lap {int(ride.distance // 4000) + 1}  ·  {distance(4000 - ride.distance % 4000)} to lap  ·  Open"
        return ""
    if ride.mode == "gpx":
        length = ride.profile.length
        if limit.kind == "time":
            remaining = distance(ceil(length - ride.distance))
            return f"Route {remaining} left  ·  {elapsed(ceil(limit.value - ride.active))} to {duration(limit.value)}"
        if limit.kind == "distance" and length != limit.value:
            goal = min(length, limit.value)
            return f"Route {distance(length)}  ·  Limit {distance(limit.value)}  ·  {distance(ceil(goal - ride.distance))} left"
        return _portion(ride.distance, length, "distance")
    if limit.kind in ("lap", "distance"):
        metres = 4000 if limit.kind == "lap" else limit.value
        if ride.mode == "training":
            return f"{distance(metres)}  ·  {distance(ceil(metres - ride.distance))} left  ·  Plan {elapsed(ceil(ride.duration - ride.active))}"
        return _portion(ride.distance, metres, "distance")
    if ride.mode == "training" and limit.kind == "time" and limit.value != ride.workout.duration:
        left = elapsed(ceil(ride.duration - ride.active))
        return f"Plan {duration(ride.workout.duration)}  ·  Limit {duration(limit.value)}  ·  {left} left"
    return _portion(ride.active, ride.duration, "time")


def result_title(ride):
    if ride.finish_reason == "manual" and ride.mode == "ftp_test":
        return "FTP test interrupted"
    return {"manual": "Ride ended early" if ride.limit.kind != "open" else "Ride stopped",
            "route": "Lap complete" if ride.mode == "freeride" else "Route complete",
            "workout": "Workout complete", "ftp_test": "FTP test complete",
            "ramp_test": "Ramp test complete", "ramp_limit": "ERG limit reached",
            "ramp_early": "Ramp ended early", "ramp_interrupted": "Ramp test interrupted",
            "time": "Time limit reached", "distance": "Distance limit reached"}[ride.finish_reason]


def result_detail(ride):
    if ride.ramp:
        if ride.finish_reason == "ramp_limit":
            return "No estimate. A higher step would exceed the selected limit or the available trainer power."
        if ride.finish_reason == "ramp_interrupted":
            return "No estimate. The test needs uninterrupted power readings and ERG control."
        if ride.finish_reason == "ramp_early":
            return "No estimate. Complete at least 60 seconds of the ramp after the 5 min warm-up."
        return f"Best 60 seconds   {ride.ramp.best:.1f} W\nEstimated FTP (75%)   {ride.estimated_ftp()} W"
    if ftp := ride.estimated_ftp():
        return f"20 min average   {ride.ftp_effort_average():.1f} W\nEstimated FTP (95%)   {ftp} W"
    if ride.mode in ("training", "ftp_test"):
        done = duration(ride.active) if ride.active % 60 == 0 else elapsed(ride.active)
        return f"{done} of {duration(ride.workout.duration)}"
    if ride.mode == "gpx":
        return f"{completed_distance(ride.distance)} of {distance(ride.profile.length)}"
    if ride.limit.kind == "time":
        return f"{elapsed(ride.active)} of {duration(ride.limit.value)}"
    if ride.limit.kind == "distance":
        return f"{completed_distance(ride.distance)} of {distance(ride.limit.value)}"
    if ride.limit.kind == "lap":
        return f"{completed_distance(ride.distance)} of {distance(ride.profile.length)}"
    if ride.mode == "freeride":
        laps = int(ride.distance // 4000)
        return f"Pine Pass  ·  {laps} full {'lap' if laps == 1 else 'laps'}"
    return "No time or distance goal."
