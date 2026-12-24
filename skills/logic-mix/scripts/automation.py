#!/usr/bin/env python3
# NOT PROVEN LIVE in this form. The method set LinnDrum's volume automation in "Too Familiar" v5c on 2026-12-23.
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyobjc-framework-ApplicationServices"]
# ///
"""Read and write track automation points through Logic's Track Automation Event List.

  uv run automation.py --record copy-record.json read  --track STRIP
  uv run automation.py --record copy-record.json ride  --track STRIP --from BAR --to BAR --db +3 --plan plan.json
  uv run automation.py --record copy-record.json apply --plan plan.json --log log.json --approved
  uv run automation.py --record copy-record.json undo  --log log.json --approved

Open the list first: select the track, then Control-Command-E. "ride" changes the volume of one section (whole bars,
the bar after --to is untouched) and only writes a plan: show it to the user. "apply" needs their yes.
Levels are Logic's own 0 to 127 steps, so a decibel value is met to the nearest step (about 0.15 dB near 0 dB).
Positions are bar, beat, division, tick, with 4 divisions a beat and 240 ticks a division. --beats is beats a bar.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from event_list import (CHANNEL, NUMBER, POSITION, VALUE, EventList, Logic, Stop, check_copy,  # noqa: E402
                        list_window, load_record, press_delete_key, walk)

VOLUME = 7
FADER_CHANNEL = 1
COLUMNS = {POSITION: 4, CHANNEL: 1, NUMBER: 1, VALUE: 1}
CH, NUM, VAL = 4, 5, 6  # places in a row's tuple, after the four position numbers
SCALE = Path(__file__).resolve().parents[1] / "references" / "volume-scale.json"  # step -> dB, measured in Logic


def ticks(position, beats):
    bar, beat, division, tick = position
    return (((bar - 1) * beats + beat - 1) * 4 + division - 1) * 240 + tick - 1


def place(tick, beats):
    division, tick = divmod(tick, 240)
    beat, division = divmod(division, 4)
    bar, beat = divmod(beat, beats)
    return [bar + 1, beat + 1, division + 1, tick + 1]


def load_scale(path=SCALE):
    if not path.exists():
        raise Stop(f"no volume scale at {path}: it has to be measured in Logic first")
    return {int(k): v for k, v in json.loads(path.read_text()).items()}


def shift(value, db, scale):
    """The step whose level is closest to value + db."""
    if value == 0:
        return 0  # silence stays silence
    wanted = scale[value] + db
    if wanted > max(scale.values()) + 0.1:
        raise Stop(f"{wanted:+.1f} dB is above the top of the fader; nothing planned")
    return min((v for v in scale if v), key=lambda v: abs(scale[v] - wanted))


def value_at(points, tick):
    """The level at a tick: a straight line between two points, held before the first and after the last."""
    before = [p for p in points if p[0] <= tick]
    after = [p for p in points if p[0] > tick]
    if not before:
        return after[0][1]
    if not after:
        return before[-1][1]
    (t0, v0), (t1, v1) = before[-1], after[0]
    return round(v0 + (v1 - v0) * (tick - t0) / (t1 - t0))


def plan_ride(rows, first_bar, last_bar, db, scale, beats=4):
    """Raise or lower bars first_bar..last_bar by db. Points at both edges keep the neighbours as they were."""
    if last_bar < first_bar:
        raise Stop("--to is before --from; nothing planned")
    points = sorted((ticks(r[:4], beats), r[VAL]) for r in rows if r[NUM] == VOLUME and r[CH] == FADER_CHANNEL)
    if not points:
        raise Stop("this track has no volume automation. Add a first point in Logic by hand, then run this again")
    if len({t for t, _ in points}) != len(points):
        raise Stop("two volume points share a position; nothing planned")
    start, end = ticks([first_bar, 1, 1, 1], beats), ticks([last_bar + 1, 1, 1, 1], beats)
    old = dict(points)
    edges = [(start - 1, value_at(points, start - 1)), (start, shift(value_at(points, start), db, scale)),
             (end - 1, shift(value_at(points, end - 1), db, scale)), (end, value_at(points, end))]
    if start == 0:
        edges = edges[1:]
    change = [(t, v, shift(v, db, scale)) for t, v in points if start <= t < end]
    add = [(t, v) for t, v in edges if t not in old]
    return {"add": [[place(t, beats), v] for t, v in add],
            "change": [[place(t, beats), before, after] for t, before, after in change if before != after]}


def row_of(position, value, number=VOLUME):
    return (*position, FADER_CHANNEL, number, value)


def add_point(events, create, position, value, log):
    """Create a row, then make it a silent volume point, move it, and only then give it its level."""
    before, _ = events.read()
    events.guard()
    create()
    after, _ = events.read()
    fresh = list(after)
    for row in before:
        if row in fresh:
            fresh.remove(row)
    if len(after) != len(before) + 1 or len(fresh) != 1:
        raise Stop(f"adding a point gave {fresh}; stopped. Use Logic's Undo History")
    row = fresh[0]
    log.append({"created": list(row), "for": list(row_of(position, value))})
    if row[CH] != FADER_CHANNEL:
        raise Stop(f"the new point is on channel {row[CH]}; stopped")
    # by tens and back, so the number never rests on 3 (solo)
    for field, target in ((VAL, 0), (NUM, 10), (NUM, VOLUME), (3, position[3]), (2, position[2]),
                          (1, position[1]), (0, position[0]), (VAL, value)):
        row = events.change(row, field, target, log)
    return row


def apply_plan(events, create, plan, log):
    rows, _ = events.read()
    for position, before, _ in plan["change"]:
        if rows.count(row_of(position, before)) != 1:
            raise Stop(f"the point at {position} is not {before} any more: make a new plan. Nothing changed")
    taken = {r[:4] for r in rows if r[NUM] == VOLUME and r[CH] == FADER_CHANNEL}
    if any(tuple(position) in taken for position, _ in plan["add"]):
        raise Stop("a point is already where one would be added: make a new plan. Nothing changed")
    expected = list(rows)
    for position, value in plan["add"]:
        add_point(events, create, position, value, log)
        expected.append(row_of(position, value))
    for position, before, after in plan["change"]:
        events.change(row_of(position, before), VAL, after, log)
        expected.remove(row_of(position, before))
        expected.append(row_of(position, after))
    check(events, expected)


def undo_plan(events, plan, delete=press_delete_key):
    rows, _ = events.read()
    expected = list(rows)
    for position, before, after in plan["change"]:
        if row_of(position, after) in rows:
            events.change(row_of(position, after), VAL, before)
            expected.remove(row_of(position, after))
            expected.append(row_of(position, before))
    for position, value in plan["add"]:
        if row_of(position, value) in rows:
            events.delete(row_of(position, value), delete)
            expected.remove(row_of(position, value))
    check(events, expected)


def check(events, expected):
    rows, _ = events.read()
    if sorted(rows) != sorted(expected):
        raise Stop(f"the list differs from the plan. Missing {sorted(set(expected) - set(rows))}, "
                   f"extra {sorted(set(rows) - set(expected))}")


def create_button(logic, window):
    """The list's button for a new event."""
    found = [e for e in walk(logic, window) if logic.get(e, "AXRole") in ("AXButton", "AXMenuButton")
             and any(word in str(logic.get(e, a)) for a in ("AXDescription", "AXTitle", "AXHelp")
                     for word in ("Create Event", "Add Event", "Create event", "Add event"))]
    if len(found) != 1:
        raise Stop(f"found {len(found)} buttons that add an event; nothing changed")
    return found[0]


def write_new(path, data):
    with open(path, "x") as file:  # never over an older plan or log
        json.dump(data, file, indent=1, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", required=True, help="copy-record.json in the mix folder")
    commands = parser.add_subparsers(dest="command", required=True)
    reader = commands.add_parser("read")
    ride = commands.add_parser("ride")
    for command in (reader, ride):
        command.add_argument("--track", required=True, help="track name, as in the list's title")
    ride.add_argument("--from", dest="first", type=int, required=True)
    ride.add_argument("--to", dest="last", type=int, required=True, help="last bar that changes")
    ride.add_argument("--db", type=float, required=True)
    ride.add_argument("--beats", type=int, default=4)
    ride.add_argument("--plan", required=True)
    apply = commands.add_parser("apply")
    apply.add_argument("--plan", required=True)
    undo = commands.add_parser("undo")
    for command in (apply, undo):
        command.add_argument("--log", required=True)
        command.add_argument("--approved", action="store_true", help="the user said yes to this plan")
    args = parser.parse_args()
    load_record(args.record)
    if args.command in ("apply", "undo") and not args.approved:
        raise SystemExit("show the plan to the user first; --approved only after their yes. Nothing changed")
    saved = json.loads(Path(args.plan if args.command == "apply" else args.log).read_text()) \
        if args.command in ("apply", "undo") else None
    plan = saved["plan"] if args.command == "undo" else saved
    track = args.track if plan is None else plan["track"]

    logic = Logic()
    project = check_copy(args.record, logic.open_projects())
    if plan is not None and plan["project"] != str(project):
        raise SystemExit(f"this plan is for {plan['project']}; nothing changed")
    window = list_window(logic, project.name, f":{track} - Event List")
    if "Track Automation" not in logic.get(window, "AXTitle"):
        raise SystemExit("that is not a Track Automation list; nothing changed")
    events = EventList(logic, window, COLUMNS)

    if args.command == "read":
        rows, other = events.read()
        print(json.dumps({"track": track, "points": [
            {"position": r[:4], "channel": r[CH], "number": r[NUM], "value": r[VAL]} for r in rows],
            "rows_not_readable": other}, indent=1))
    elif args.command == "ride":
        rows, other = events.read()
        plan = {"project": str(project), "track": track, "db": args.db, "bars": [args.first, args.last],
                **plan_ride(rows, args.first, args.last, args.db, load_scale(), args.beats)}
        write_new(args.plan, plan)
        print(json.dumps(plan, indent=1))
        if other:
            print(f"note: {other} rows could not be read", file=sys.stderr)
    elif args.command == "apply":
        if Path(args.log).exists():
            raise SystemExit(f"{args.log} exists; choose a new name. Nothing changed")
        log = []
        try:
            button = create_button(logic, window) if plan["add"] else None
            apply_plan(events, lambda: logic.press(button), plan, log)
        finally:
            write_new(args.log, {"plan": plan, "steps": log})
        print(f"done and read back: {len(plan['add'])} points added, {len(plan['change'])} changed")
    else:
        undo_plan(events, plan)
        print("undone and read back. A level set by hand between two steps comes back to the nearest step")


if __name__ == "__main__":
    main()
