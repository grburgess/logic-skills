"""Shared code for Logic's Event List: read every row, change one number of one row, add or delete a row.

Used by automation.py and notes.py. The method worked live on 2026-12-23 ("Too Familiar" v5 and v5c, Logic 13.0.1);
this rewritten version is NOT PROVEN LIVE yet.

What Logic does: only rows on screen are filled in, so reading scrolls. AXIncrement and AXDecrement move a number
by 10, writing AXValue moves it by 1. A changed position sorts the row to a new place, so rows are found by content.
"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from logic_ax import Logic, check_copy, load_record  # noqa: E402,F401

POSITION, NUMBER, VALUE, LENGTH = 2, 5, 6, 7  # columns
CHANNEL = 4


class Stop(SystemExit):
    """Raised when Logic does something not expected. What was done so far is in the log."""


def front():
    return subprocess.check_output(["osascript", "-e", 'tell application "System Events" to get name of first '
                                    'process whose frontmost is true'], text=True).strip()


def walk(logic, element, depth=0, limit=30):
    yield element
    if depth < limit:
        for child in logic.kids(element):
            yield from walk(logic, child, depth + 1, limit)


class EventList:
    """One open Event List. `columns` says how many numbers a full row has in each column we use."""

    def __init__(self, logic, window, columns, in_front=front):
        self.logic, self.window, self.columns, self.in_front = logic, window, columns, in_front
        tables = [e for e in walk(logic, window) if logic.get(e, "AXRole") == "AXTable"]
        if len(tables) != 1:
            raise Stop(f"expected one event table, found {len(tables)}; nothing changed")
        self.table = tables[0]
        bars = [e for e in walk(logic, window) if logic.get(e, "AXRole") == "AXScrollBar"
                and "Vertical" in str(logic.get(e, "AXOrientation")) and self.table in self._siblings(e)]
        self.bar = bars[0] if len(bars) == 1 else None

    def _siblings(self, element):
        parent = self.logic.get(element, "AXParent")
        return self.logic.kids(parent) if parent is not None else []

    def rows(self):
        return list(self.logic.get(self.table, "AXRows") or [])

    def sliders(self, row):
        cells = self.logic.kids(row)
        if len(cells) <= max(self.columns):
            return None
        found = []
        for column, count in self.columns.items():
            inside = [e for e in walk(self.logic, cells[column], 0, 4) if self.logic.get(e, "AXRole") == "AXSlider"]
            if len(inside) != count:
                return None
            found += [(column, e) for e in inside]
        return found

    def shown(self, column, element):
        """The number Logic shows. Velocities are stored on a larger scale, so their text counts."""
        text = self.logic.get(element, "AXValueDescription") if column == VALUE else None
        try:
            return int(text) if text is not None else int(self.logic.get(element, "AXValue"))
        except (TypeError, ValueError):
            raise Stop(f"cannot read a number from {text!r}; stopped")

    def key(self, row):
        """All numbers of a row as one tuple, or None if Logic has not filled it in."""
        sliders = self.sliders(row)
        return None if sliders is None else tuple(self.shown(c, e) for c, e in sliders)

    def read(self):
        """Every row, scrolling through the list. Rows that never fill in (other event kinds) are counted."""
        keys = {}

        def collect():
            rows = self.rows()
            for index, row in enumerate(rows):
                if index not in keys:
                    key = self.key(row)
                    if key is not None:
                        keys[index] = key
            return len(rows)

        total = collect()
        if self.bar is not None and len(keys) < total:
            before = self.logic.get(self.bar, "AXValue")
            steps = max(4, total // 5)
            for i in range(steps + 1):
                self.logic.set(self.bar, i / steps)
                time.sleep(0.1)
                if collect() != total:
                    raise Stop("the list changed while it was being read; nothing changed")
                if len(keys) == total:
                    break
            self.logic.set(self.bar, before or 0)
            time.sleep(0.1)
        return [keys[i] for i in sorted(keys)], total - len(keys)

    def find(self, key):
        """The one row with this content, scrolled to if needed."""
        places = [None] if self.bar is None else [None] + [i / 40 for i in range(41)]
        for place in places:
            if place is not None:
                self.logic.set(self.bar, place)
                time.sleep(0.1)
            hits = [r for r in self.rows() if self.key(r) == key]
            if len(hits) > 1:
                raise Stop(f"{len(hits)} rows read {key}: cannot tell them apart; stopped")
            if hits:
                return hits[0]
        raise Stop(f"no row reads {key}; stopped")

    def guard(self):
        name = self.in_front()
        if name != "Logic Pro":
            raise Stop(f"{name} is in front, not Logic; stopped")

    def change(self, key, field, target, log=None, encode=float):
        """Move one number to target, step by step. Returns the row's new content."""
        for _ in range(400):
            if key[field] == target:
                return key
            self.guard()
            _, element = self.sliders(self.find(key))[field]
            gap = target - key[field]
            if abs(gap) >= 10:
                self.logic.ax.AXUIElementPerformAction(element, "AXIncrement" if gap > 0 else "AXDecrement")
                want = key[field] + (10 if gap > 0 else -10)
            else:
                want = key[field] + (1 if gap > 0 else -1)
                self.logic.set(element, encode(want))
            new = key[:field] + (want,) + key[field + 1:]
            self.wait_for(new, key)
            if log is not None:
                log.append({"from": list(key), "to": list(new)})
            key = new
        raise Stop(f"{key} did not reach {target}; stopped")

    def wait_for(self, new, old):
        for _ in range(30):
            time.sleep(0.1)
            visible = [self.key(r) for r in self.rows()]
            if new in visible:
                return
        try:
            self.find(new)
        except Stop:
            raise Stop(f"expected {new} after changing {old}, but it is not there; stopped. Use Logic's Undo History")

    def delete(self, key, press_delete):
        """Select one row, check that nothing else is selected, delete it, check that only it went."""
        before, _ = self.read()
        row = self.find(key)
        self.guard()
        self.logic.ax.AXUIElementSetAttributeValue(self.table, "AXSelectedRows", [row])
        time.sleep(0.3)
        chosen = [self.key(r) for r in self.logic.get(self.table, "AXSelectedRows") or []]
        if chosen != [key]:
            raise Stop(f"selected {chosen}, wanted only {key}; nothing deleted")
        self.guard()
        press_delete()
        time.sleep(0.5)
        after, _ = self.read()
        expected = list(before)
        expected.remove(key)
        if sorted(after) != sorted(expected):
            raise Stop(f"after deleting {key} the list is not as expected; stopped. Use Logic's Undo History")


def list_window(logic, project, title_part):
    found = [w for w in logic.windows()
             if str(logic.get(w, "AXTitle") or "").startswith(project) and title_part in str(logic.get(w, "AXTitle"))]
    if len(found) != 1:
        raise Stop(f"expected one window with {title_part!r} in its title, found {len(found)}; nothing changed")
    return found[0]


def press_delete_key():
    subprocess.run(["osascript", "-e", 'tell application "System Events" to tell process "Logic Pro"\n'
                    'if frontmost is false then error "Logic is not in front"\nkey code 51\nend tell'], check=True)
