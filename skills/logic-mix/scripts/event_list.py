"""Shared code for Logic's Event List: read every row, change one number of one row, add or delete a row.

Used by automation.py and notes.py. Worked live 2026-12-24 on a throwaway copy (Logic 13.0.1).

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


def walk(logic, element, depth=0, limit=30):
    """element and everything below it, except the rows of a table: they are many and slow to visit."""
    yield element
    if depth < limit and logic.get(element, "AXRole") != "AXTable":
        for child in logic.kids(element):
            yield from walk(logic, child, depth + 1, limit)


class EventList:
    """One open Event List. `columns` says how many numbers a full row has in each column we use."""

    def __init__(self, logic, window, columns):
        self.logic, self.window, self.columns = logic, window, columns
        tables = [e for e in walk(logic, window) if logic.get(e, "AXRole") == "AXTable"]
        if len(tables) != 1:
            raise Stop(f"expected one event table, found {len(tables)}; nothing changed")
        self.table = tables[0]
        self.names = {}  # row content -> what Logic calls it ("Volume", "Pan", a plug-in's knob), from read()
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
        value = self.logic.get(element, "AXValueDescription" if column == VALUE else "AXValue")
        return None if value is None else int(value)

    def key(self, row):
        """All numbers of a row as one tuple, or None if Logic has not filled it in (or is redrawing it)."""
        sliders = self.sliders(row)
        numbers = None if sliders is None else tuple(self.shown(c, e) for c, e in sliders)
        return None if numbers is None or None in numbers else numbers

    def placed(self, attribute):
        """[(place in the list, row)]. A row Logic is redrawing has no place for a moment and is left out."""
        rows = [(self.logic.get(r, "AXIndex"), r) for r in self.logic.get(self.table, attribute) or []]
        return [(int(place), row) for place, row in rows if place is not None]

    def name(self, row):
        cells = list(walk(self.logic, self.logic.kids(row)[LENGTH], 0, 2))
        return next((str(self.logic.get(e, "AXDescription")) for e in cells if self.logic.get(e, "AXDescription")), None)

    def visible(self):
        """The rows on screen, the only ones Logic fills in."""
        return self.placed("AXVisibleRows")

    def scroll_places(self, total):
        if self.bar is None:
            return []
        steps = 2 * total // max(1, len(self.visible())) + 2
        return [i / steps for i in range(steps + 1)]

    def read(self):
        """Every row, scrolling through the list. Rows that never fill in (other event kinds) are counted."""
        keys, total = {}, len(self.rows())
        if not self.visible():
            raise Stop("Logic shows no rows: the list is empty, or the screen is off or locked; nothing changed")
        for scroll in [None, *self.scroll_places(total)]:
            if scroll is not None:
                self.logic.set(self.bar, scroll)
                time.sleep(0.1)
            for place, row in self.visible():
                if place not in keys:
                    key = self.key(row)
                    if key is not None:
                        keys[place] = key
                        self.names[key] = self.name(row)
            if len(self.rows()) != total:
                raise Stop("the list changed while it was being read; nothing changed")
            if len(keys) == total:
                break
        return [keys[i] for i in sorted(keys)], total - len(keys)

    def on_screen(self, key):
        """The one visible or selected row with this content, or None. Its place is remembered."""
        hits = [(place, row) for place, row in self.visible() if self.key(row) == key]
        if not hits:
            hits = [(place, row) for place, row in self.placed("AXSelectedRows") if self.key(row) == key]
        if len(hits) > 1:
            raise Stop(f"{len(hits)} rows read {key}: cannot tell them apart; stopped")
        if not hits:
            return None
        self.place = hits[0][0]
        return hits[0][1]

    def find(self, key):
        """The one row with this content, scrolled to if needed."""
        for scroll in [None, *self.scroll_places(len(self.rows()))]:
            if scroll is not None:
                self.logic.set(self.bar, scroll)
                time.sleep(0.1)
            row = self.on_screen(key)
            if row is not None:
                return row
        raise Stop(f"no row reads {key}; stopped")

    def same_place(self, key):
        """The row where the last one was found, if it reads key. Logic makes new row elements after each change."""
        rows = self.rows()
        row = rows[self.place] if self.place < len(rows) else None
        return row if row is not None and self.key(row) == key else None

    def slider(self, key, field):
        for _ in range(20):
            row = self.same_place(key) or self.find(key)
            sliders = self.sliders(row)
            if sliders is not None:
                return sliders[field][1]
            time.sleep(0.05)  # Logic is redrawing the row
        raise Stop(f"the row {key} cannot be read; stopped")

    def selected(self):
        """Content of the selected rows. A single one is scrolled to if it is off screen."""
        rows = self.placed("AXSelectedRows")
        if len(rows) == 1 and self.key(rows[0][1]) is None and self.bar is not None:
            self.logic.set(self.bar, rows[0][0] / max(1, len(self.rows()) - 1))
            time.sleep(0.1)
            rows = self.placed("AXSelectedRows")
        return [self.key(r) for _, r in rows]

    def guard(self):
        if not self.logic.get(self.logic.app, "AXFrontmost"):
            raise Stop("another app is in front, not Logic; stopped")

    def change(self, key, field, target, log=None, encode=float):
        """Move one number to target, step by step. Returns the row's new content."""
        self.find(key)
        for _ in range(400):
            if key[field] == target:
                return key
            gap = target - key[field]
            size = 10 if abs(gap) >= 10 else 1
            new = key[:field] + (key[field] + (size if gap > 0 else -size),) + key[field + 1:]
            self.step(key, new, field, size, encode)
            if log is not None:
                log.append({"from": list(key), "to": list(new)})
            key = new
        raise Stop(f"{key} did not reach {target}; stopped")

    def step(self, old, new, field, size, encode):
        """One step, repeated only while the row still reads old: Logic now and then ignores one while it redraws."""
        for _ in range(4):
            self.guard()
            element = self.slider(old, field)
            if size == 10:
                up = new[field] > old[field]
                self.logic.ax.AXUIElementPerformAction(element, "AXIncrement" if up else "AXDecrement")
            else:
                self.logic.set(element, encode(new[field]))
            if self.reads(new):
                return
            if self.on_screen(old) is None:
                break
        try:
            self.find(new)
        except Stop:
            raise Stop(f"expected {new} after changing {old}, but it is not there; stopped. Undo with the log, "
                       "or use Logic's Undo History")

    def reads(self, new):
        """Wait until a row reads new: usually in the same place, elsewhere if its position changed."""
        for _ in range(25):
            time.sleep(0.03)
            if self.same_place(new) or self.on_screen(new):
                return True
        return False

    def take_keyboard(self):
        """Give the list the keyboard and make sure it has it. On 2026-12-24 a Delete key meant for the list went to
        the Mixer, and Logic offered to delete a channel strip."""
        self.logic.ax.AXUIElementPerformAction(self.window, "AXRaise")
        self.logic.ax.AXUIElementSetAttributeValue(self.window, "AXMain", True)
        time.sleep(0.3)
        self.logic.ax.AXUIElementSetAttributeValue(self.table, "AXFocused", True)
        time.sleep(0.3)
        if (self.logic.get(self.logic.app, "AXFocusedWindow") != self.window
                or self.logic.get(self.logic.app, "AXFocusedUIElement") != self.table):
            raise Stop("the event list does not have the keyboard; no key pressed")

    def delete(self, key, press_delete):
        """Select one row, check that nothing else is selected, delete it, check that only it went."""
        before, _ = self.read()
        self.guard()
        self.take_keyboard()
        self.logic.ax.AXUIElementSetAttributeValue(self.table, "AXSelectedRows", [self.find(key)])
        time.sleep(0.3)
        chosen = self.selected()
        if chosen != [key]:
            raise Stop(f"selected {chosen}, wanted only {key}; nothing deleted")
        self.guard()
        self.take_keyboard()
        press_delete()
        time.sleep(0.5)
        after, _ = self.read()
        expected = list(before)
        expected.remove(key)
        if sorted(after) != sorted(expected):
            raise Stop(f"after deleting {key} the list is not as expected; stopped. Use Logic's Undo History")


def list_window(logic, project, title_part):
    stem = project.removesuffix(".logicx")  # Logic shows a project's title with or without it
    found = [w for w in logic.windows()
             if str(logic.get(w, "AXTitle") or "").startswith((f"{stem} - ", f"{stem}.logicx - "))
             and title_part in str(logic.get(w, "AXTitle"))]
    if len(found) != 1:
        raise Stop(f"expected one window with {title_part!r} in its title, found {len(found)}; nothing changed")
    return found[0]


def press_delete_key():
    subprocess.run(["osascript", "-e", 'tell application "System Events" to tell process "Logic Pro"\n'
                    'if frontmost is false then error "Logic is not in front"\nkey code 51\nend tell'], check=True)
