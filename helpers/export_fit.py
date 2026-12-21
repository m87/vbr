import argparse
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from fit_tool.fit_file_builder import FitFileBuilder
from fit_tool.profile.messages.activity_message import ActivityMessage
from fit_tool.profile.messages.event_message import EventMessage
from fit_tool.profile.messages.file_id_message import FileIdMessage
from fit_tool.profile.messages.lap_message import LapMessage
from fit_tool.profile.messages.record_message import RecordMessage
from fit_tool.profile.messages.session_message import SessionMessage
from fit_tool.profile.profile_type import Activity, Event, EventType, FileType, Manufacturer, Sport, SubSport


def timestamp(row):
    return int(row["utc"]) * 1000


def add(builder, cls, **fields):
    message = cls()
    for name, value in fields.items():
        setattr(message, name, value)
    builder.add(message)


def build_fit(log, include_hr):
    builder = FitFileBuilder()
    start = end = None
    running = False
    for line in log:
        row = json.loads(line)
        kind = row["kind"]
        stamp = timestamp(row)
        if kind == "start":
            start = stamp
            add(builder, FileIdMessage, type=FileType.ACTIVITY.value,
                manufacturer=Manufacturer.DEVELOPMENT.value, product=0, time_created=start)
        if kind == "record":
            fields = {key: row[key] for key in ("distance", "speed", "altitude")}
            if "power_w" in row:
                fields["power"] = round(row["power_w"])
            if "cadence_rpm" in row:
                fields["cadence"] = int(row["cadence_rpm"])
                fields["fractional_cadence"] = row["cadence_rpm"] % 1
            bpm = row.get("heart_rate_bpm")
            if include_hr and bpm is not None and 1 <= bpm <= 254:
                fields["heart_rate"] = int(bpm)
            add(builder, RecordMessage, timestamp=stamp, **fields)
        if kind in ("start", "resume", "pause", "finish"):
            active = kind in ("start", "resume")
            if active != running:
                add(builder, EventMessage, timestamp=stamp, event=Event.TIMER.value,
                    event_type=(EventType.START if active else EventType.STOP_ALL).value)
            running = active
        if kind == "finish":
            end = row
    if start is None or end is None:
        raise ValueError("Incomplete ride log.")
    totals = dict(timestamp=timestamp(end), start_time=start, total_timer_time=end["active"],
                  total_elapsed_time=end["elapsed"], total_distance=end["distance"],
                  total_ascent=round(end["ascent"]), sport=Sport.CYCLING.value,
                  sub_sport=SubSport.VIRTUAL_ACTIVITY.value, message_index=0)
    add(builder, LapMessage, event=Event.LAP.value, event_type=EventType.STOP.value, **totals)
    add(builder, SessionMessage, event=Event.SESSION.value, event_type=EventType.STOP.value,
        num_laps=1, first_lap_index=0, **totals)
    add(builder, ActivityMessage, timestamp=timestamp(end), num_sessions=1,
        total_timer_time=end["active"], type=Activity.MANUAL.value,
        event=Event.ACTIVITY.value, event_type=EventType.STOP.value)
    return builder.build_bytes()


def export(log, destination, include_hr):
    payload = build_fit(log, include_hr)
    output = NamedTemporaryFile(dir=destination.parent, delete=False)
    temporary = Path(output.name)
    try:
        with output:
            output.write(payload)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def main():
    import sys
    if len(sys.argv) == 3 and sys.argv[1] == "--strava":
        from strava import serve
        serve(Path(sys.argv[2]), build_fit)
        return
    parser = argparse.ArgumentParser()
    parser.add_argument("log", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--include-hr", action="store_true")
    args = parser.parse_args()
    with args.log.open(encoding="utf-8") as log:
        export(log, args.destination, args.include_hr)


if __name__ == "__main__":
    main()
