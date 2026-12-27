"""automation.py and notes.py against a stand-in for Logic's Event List: no Accessibility call is made."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import automation  # noqa: E402
import event_list  # noqa: E402
import notes  # noqa: E402

SCALE = {v: round((v - 90) / 6, 2) for v in range(1, 128)}  # invented: 90 is 0 dB, 6 steps a dB
V5C = [(28, 4, 1, 183, 1, 7, 92), (36, 4, 4, 112, 1, 7, 92), (37, 1, 1, 239, 1, 7, 82), (75, 3, 2, 181, 1, 7, 82),
       (40, 1, 1, 1, 8, 1, 60)]
NOTES = [(65, 1, 1, 18, 50, 90, 2, 3, 1, 232), (65, 1, 1, 24, 60, 93, 2, 0, 1, 61), (67, 1, 1, 28, 59, 93, 0, 3, 2, 73)]


class FakeLogic:
    """A list of rows. Shows `page` rows from the scroll position on, sorts by position after every change."""

    def __init__(self, rows, columns, page=1000, ignore=0):  # ignore=3: every third step does nothing
        self.data = [list(r) for r in rows]
        self.columns, self.page, self.ignore = columns, page, ignore
        self.scroll, self.selected, self.seen, self.asked = 0.0, [], [], 0
        self.table = {"AXRole": "AXTable"}
        self.bar = {"AXRole": "AXScrollBar", "AXOrientation": "AXVerticalOrientation"}
        self.area = {"AXRole": "AXScrollArea", "children": [self.table, self.bar]}
        self.table["AXParent"] = self.bar["AXParent"] = self.area
        self.window = {"AXRole": "AXWindow", "children": [self.area]}
        self.ax = SimpleNamespace(AXUIElementPerformAction=self.act, AXUIElementSetAttributeValue=self.select)
        self.app, self.focus, self.front = {}, True, True
        self.sort()

    def sort(self):
        self.data.sort(key=lambda r: r[:4])

    def first(self):
        return round(self.scroll * max(0, len(self.data) - self.page))

    def get(self, e, attribute):
        if e is self.app and attribute == "AXFrontmost":
            return self.front
        if e is self.app:
            return {"AXFocusedWindow": self.window, "AXFocusedUIElement": self.table}[attribute] if self.focus else None
        if e is self.bar and attribute == "AXValue":
            return self.scroll
        if e is self.table and attribute in ("AXRows", "AXVisibleRows", "AXSelectedRows"):
            rows = [{"AXRole": "AXRow", "row": r, "AXIndex": i, "shown": self.first() <= i < self.first() + self.page}
                    for i, r in enumerate(self.data)]
            if attribute == "AXVisibleRows":
                return [r for r in rows if r["shown"]]
            return rows if attribute == "AXRows" else [r for r in rows if any(r["row"] is s for s in self.selected)]
        if "field" in e and attribute == "AXValue":
            return float(e["row"][e["field"]])
        if "field" in e and attribute == "AXValueDescription":
            return str(e["row"][e["field"]])
        return e.get(attribute)

    def kids(self, e):
        if "row" not in e or "field" in e:
            return e.get("children", [])
        cells, field = [{"AXRole": "AXCell", "children": []} for _ in range(8)], 0
        if e["shown"]:
            for column, count in self.columns.items():
                for _ in range(count):
                    cells[column]["children"].append({"AXRole": "AXSlider", "row": e["row"], "field": field})
                    field += 1
        return cells

    def put(self, e, value):
        self.asked += 1
        if self.ignore and self.asked % self.ignore == 0:
            return
        e["row"][e["field"]] = value
        self.seen.append(tuple(e["row"]))
        self.sort()

    def set(self, e, value):
        if e is self.bar:
            self.scroll = value
        else:
            now = e["row"][e["field"]]
            if value > 1000:  # a velocity code: the top 7 bits hold the velocity
                value = int(value) >> 25
            assert abs(value - now) == 1, "one step at a time"
            self.put(e, int(value))

    def act(self, e, action):
        if action != "AXRaise":
            self.put(e, e["row"][e["field"]] + (10 if action == "AXIncrement" else -10))

    def select(self, e, attribute, rows):
        if attribute == "AXSelectedRows":
            self.selected = [r["row"] for r in rows]

    def rows(self):
        return sorted(tuple(r) for r in self.data)

    def create(self):
        self.data.append([126, 1, 4, 11, 1, 0, 64])
        self.selected = [self.data[-1]]
        self.sort()

    def delete(self):
        self.data = [r for r in self.data if not any(r is s for s in self.selected)]


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda seconds: None)


def events(fake):
    return event_list.EventList(fake, fake.window, fake.columns)


def test_reading_scrolls_until_every_row_was_seen():
    rows = [(b, 1, 1, 1, 1, 7, 80) for b in range(1, 61)]
    fake = FakeLogic(rows, automation.COLUMNS, page=9)
    assert events(fake).read() == (rows, 0)
    assert events(fake).find(rows[-1])


def test_a_screen_that_is_off_is_not_an_empty_list():
    with pytest.raises(SystemExit, match="screen is off"):
        events(FakeLogic(V5C, automation.COLUMNS, page=0)).read()


def test_position_and_ticks():
    assert automation.ticks([61, 1, 1, 1], 4) == 230400
    for tick in (0, 1, 959, 3839, 3840, 230399):
        assert automation.ticks(automation.place(tick, 4), 4) == tick
    assert automation.place(automation.ticks([37, 1, 1, 1], 4) - 1, 4) == [36, 4, 4, 240]


def test_a_ride_like_the_one_in_the_first_song():
    plan = automation.plan_ride(V5C, 37, 60, 2, SCALE)
    assert [p for p, _ in plan["add"]] == [[36, 4, 4, 240], [37, 1, 1, 1], [60, 4, 4, 240], [61, 1, 1, 1]]
    assert [v for _, v in plan["add"]] == [89, 100, 94, 82]  # 89 is what was written live in v5c
    assert plan["change"] == [[[37, 1, 1, 239], 82, 94]]


def test_ride_refuses():
    with pytest.raises(SystemExit, match="above the top"):
        automation.plan_ride(V5C, 37, 60, 9, SCALE)
    with pytest.raises(SystemExit, match="no volume automation"):
        automation.plan_ride(V5C[-1:], 37, 60, 2, SCALE)
    with pytest.raises(SystemExit, match="before --from"):
        automation.plan_ride(V5C, 60, 37, 2, SCALE)
    assert automation.shift(0, 3, SCALE) == 0


def test_apply_then_undo_and_nothing_but_volume_is_touched():
    fake = FakeLogic(V5C, automation.COLUMNS, page=3)
    plan, log = automation.plan_ride(V5C, 37, 60, 2, SCALE), []
    automation.apply_plan(events(fake), fake.create, plan, log)
    assert fake.rows() == sorted(V5C[:2] + V5C[3:] + [(37, 1, 1, 239, 1, 7, 94), (36, 4, 4, 240, 1, 7, 89),
                                 (37, 1, 1, 1, 1, 7, 100), (60, 4, 4, 240, 1, 7, 94), (61, 1, 1, 1, 1, 7, 82)])
    own = [r for r in fake.seen if r[automation.CH] == 1]
    assert max(r[automation.NUM] for r in own) == 7  # 10 is pan: passing it set LinnDrum hard left on 2026-12-24
    assert all(r[automation.VAL] == 0 for r in own if 0 < r[automation.NUM] < 7) and log  # 3 is solo
    assert automation.undo_plan(events(fake), {"plan": plan, "steps": log}, fake.delete) == []
    assert fake.rows() == sorted(V5C)


@pytest.mark.parametrize("part", [0.01, 0.1, 0.3, 0.5, 0.8, 0.98])  # 0.98: while changing the point that existed
def test_undo_after_an_apply_that_was_cut_short(part):
    whole = FakeLogic(V5C, automation.COLUMNS)
    automation.apply_plan(events(whole), whole.create, automation.plan_ride(V5C, 37, 60, 2, SCALE), [])
    fake = FakeLogic(V5C, automation.COLUMNS, page=3)
    plan, log, list_ = automation.plan_ride(V5C, 37, 60, 2, SCALE), [], events(fake)
    guard = list_.guard

    def cut():
        fake.front = len(fake.seen) < part * len(whole.seen)
        guard()

    list_.guard = cut
    with pytest.raises(SystemExit, match="another app"):
        automation.apply_plan(list_, fake.create, plan, log)
    fake.front = True
    assert automation.undo_plan(events(fake), {"plan": plan, "steps": log}, fake.delete) == []
    assert fake.rows() == sorted(V5C)


def test_an_old_plan_changes_nothing():
    plan = automation.plan_ride(V5C, 37, 60, 2, SCALE)
    fake = FakeLogic([r if r[6] != 82 else (*r[:6], 70) for r in V5C], automation.COLUMNS)
    with pytest.raises(SystemExit, match="Nothing changed"):
        automation.apply_plan(events(fake), fake.create, plan, [])
    assert fake.seen == []


def test_stops_when_another_app_comes_to_the_front():
    fake = FakeLogic(V5C, automation.COLUMNS)
    fake.front = False
    with pytest.raises(SystemExit, match="another app is in front"):
        events(fake).change(V5C[0], 6, 95)
    assert fake.seen == []


def test_stops_when_logic_ignores_the_change():
    fake = FakeLogic(V5C, automation.COLUMNS, ignore=1)
    with pytest.raises(SystemExit, match="Undo History"):
        events(fake).change(V5C[0], 6, 95)


def test_a_step_logic_missed_is_repeated():
    fake = FakeLogic(V5C, automation.COLUMNS, ignore=3)
    assert events(fake).change(V5C[0], 6, 60)[6] == 60
    assert (28, 4, 1, 183, 1, 7, 60) in fake.rows()


def test_two_equal_rows_are_refused():
    fake = FakeLogic([V5C[0], V5C[0]], automation.COLUMNS)
    with pytest.raises(SystemExit, match="cannot tell them apart"):
        events(fake).change(V5C[0], 6, 95)


def test_delete_refuses_when_more_is_selected():
    fake = FakeLogic(V5C, automation.COLUMNS)
    fake.ax.AXUIElementSetAttributeValue = lambda e, a, rows: setattr(fake, "selected", fake.data[:2])
    with pytest.raises(SystemExit, match="nothing deleted"):
        events(fake).delete(V5C[0], fake.delete)
    assert fake.rows() == sorted(V5C)


def test_no_delete_key_unless_the_list_has_the_keyboard():
    fake = FakeLogic(V5C, automation.COLUMNS)
    fake.focus = False
    with pytest.raises(SystemExit, match="no key pressed"):
        events(fake).delete(V5C[0], lambda: pytest.fail("pressed Delete"))


def test_notes_change_and_come_back():
    fake = FakeLogic(NOTES, notes.COLUMNS)
    plan = [{"note": notes.as_note(NOTES[1]), "set": {"position": [65, 1, 3, 18], "velocity": 78, "length": [1, 3, 3, 67]}},
            {"note": notes.as_note(NOTES[2]), "set": {"velocity": 120}}]
    changes = notes.pairs(plan)
    notes.apply_pairs(events(fake), changes, [])
    assert fake.rows() == sorted([NOTES[0], (65, 1, 3, 18, 60, 78, 1, 3, 3, 67), (*NOTES[2][:5], 120, *NOTES[2][6:])])
    notes.apply_pairs(events(fake), [(new, old) for old, new in changes], [])
    assert fake.rows() == sorted(NOTES)


@pytest.mark.parametrize("wanted", [{"pitch": 61}, {}, {"velocity": 128}, {"velocity": 0}, {"position": [0, 1, 1, 1]},
                                    {"length": [1, 2]}, {"velocity": 80.5}])
def test_impossible_note_plans_are_refused(wanted):
    with pytest.raises(SystemExit, match="nothing changed"):
        notes.pairs([{"note": notes.as_note(NOTES[0]), "set": wanted}])


def test_velocity_code_keeps_the_velocity():
    assert all(int(notes.velocity_code(v)) >> 25 == v for v in range(128))


@pytest.mark.parametrize("module", [automation, notes])
def test_nothing_is_written_without_approval(module, monkeypatch, tmp_path):
    monkeypatch.setattr(module, "load_record", lambda path: None)
    monkeypatch.setattr(module, "Logic", lambda: pytest.fail("touched Logic"))
    (tmp_path / "plan.json").write_text(json.dumps([]))
    extra = ["--region", "x"] if module is notes else []
    monkeypatch.setattr("sys.argv", ["x", "--record", "r", "apply", "--plan", str(tmp_path / "plan.json"),
                                     "--log", str(tmp_path / "log.json"), *extra])
    with pytest.raises(SystemExit, match="yes"):
        module.main()


@pytest.mark.parametrize("shown", ["song mix v1", "song mix v1.logicx"])
def test_the_list_window_is_found_with_and_without_logicx(shown):
    """Live 2026-12-27: Logic left ".logicx" out of the title and the list was not found."""
    class Windows:
        def windows(self):
            return [f"{shown} - Track Automation Root Folder:Riff - Event List", f"{shown} - Tracks",
                    "song mix v10 - Track Automation Root Folder:Riff - Event List"]

        def get(self, window, attribute):
            return window

    assert event_list.list_window(Windows(), "song mix v1.logicx", ":Riff - Event List").startswith(f"{shown} - ")
