#!/usr/bin/env python3
"""Logic's drum kits: which note plays which drum, and the samples behind it. Reads only.

  kits.py                  the kits on this Mac and the lanes each one has
  kits.py "LinnDrum"       the lanes and notes of one kit

An acoustic kit is one of Drum Kit Designer's stereo kits: "Motown Revisited", "Retro Rock", "Smash". Its notes are those
of the GM setting, Apple's default (https://support.apple.com/guide/logicpro/lgsia2ae90f1/mac, seen 2026-12-25).
Everything else is a sampler kit from "Electronic Drum Kits". "LinnDrum" is LinnDrum Processed Kit: same samples and
notes as the LinnDrum pads in the user's projects (compared with their saved patch, 2026-12-25).

A lane exists only if the kit file has a sample on that note with a fitting name. Nothing is taken from memory.
"""
import re
import struct
import sys
from pathlib import Path

LIBRARY = Path("/Library/Application Support/Logic/Sampler Instruments/03 Drums & Percussion")
ACOUSTIC = LIBRARY / "04 Drum Kit Designer/Drum Kit Designer/Stereo v2"
MACHINE = LIBRARY / "02 Electronic Drum Kits"
EXTRAS = [LIBRARY / f"04 Drum Kit Designer/Drum Kit Designer {kind}/AP v{version} {kind}.exs"
          for kind, version in (("Claps", 1), ("Tambourine", 4), ("Shaker", 3), ("Cowbell", 1))]
SHORT = {"motown": "Motown Revisited", "linndrum": "LinnDrum Processed"}

# lane: (note in the MIDI file, note in the sampler file, what the sample or zone must be called)
ACOUSTIC_LANES = {
    "kick": (36, 36, "kick|bd"), "rim": (37, 37, "sidestick"), "snare": (38, 38, "snare center"), "clap": (39, 39, "clap"),
    "rimshot": (40, 40, "snare rimshot"), "snare_edge": (34, 34, "snare edge"),
    "hat": (42, 42, "hihat|hh"), "hat_foot": (44, 33, "hh foot close"), "hat_open": (46, 46, "hihat|hh"),
    "tom_low": (43, 43, "tom ?low"), "tom_mid": (47, 47, "tom ?mid"), "tom_high": (48, 48, "tom ?high"),
    "crash": (49, 49, "crash left"), "crash2": (57, 57, "crash right"), "ride": (51, 51, "ride outer"),
    "ride_bell": (53, 53, "ride bell"), "tamb": (54, 54, "tambourine"), "cowbell": (56, 56, "cowbell"),
    "shaker": (70, 70, "shaker")}
MACHINE_LANES = {lane: (note, note, word) for lane, note, word in (
    ("kick", 36, "kick|bd"), ("rim", 37, "rim|stick"), ("snare", 38, "snare|sd"), ("clap", 39, "clap"),
    ("snare2", 40, "snare|sd"), ("tom_low", 41, "tom"), ("hat", 42, "hat|hh"), ("tom_mid", 43, "tom"),
    ("hat_foot", 44, "hat|hh"), ("tom_high", 45, "tom"), ("hat_open", 46, "hat|hh"), ("conga_low", 47, "conga"),
    ("conga_high", 48, "conga"), ("crash", 49, "crash|cym"), ("cowbell", 50, "cowbell"), ("ride", 51, "ride|cym"),
    ("rim2", 52, "rim"), ("kick2", 53, "kick|bd"), ("shaker", 54, "shaker|cabasa"), ("tamb", 56, "tamb"),
    ("clap2", 58, "clap"))}
HAT_OPENNESS = {"hat": ":o1:", "hat_open": ":o6:"}  # Drum Kit Designer keeps seven, from closed to open


class Kit:
    """lanes: {lane: (midi note, [zone])}. A zone: (lowest velocity, highest, dB, first sample frame, end frame, file)."""

    def __init__(self, name, lanes, acoustic):
        self.name, self.lanes, self.acoustic = name, lanes, acoustic

    def note(self, lane):
        return self.lanes[lane][0]

    def zone(self, lane, velocity):
        zones = self.lanes[lane][1]
        return next((z for z in zones if z[0] <= velocity <= z[1]), zones[-1])


def read_exs(path):
    """[(note, group, name, zone)] of a sampler file."""
    data, at, zones, samples, groups = Path(path).read_bytes(), 0, [], [], []
    while at + 84 <= len(data):
        order = "<" if data[at] == 1 else ">"
        kind, size = struct.unpack(order + "II", data[at: at + 8])
        name = data[at + 20: at + 84].split(b"\0")[0].decode("latin1")
        body = data[at + 84: at + 84 + size]
        kind = kind >> 24 & 15
        if kind == 1:
            first, end = struct.unpack(order + "II", body[12:20])
            group, sample = struct.unpack(order + "ii", body[88:96])
            low, high = (body[9], body[10]) if body[10] > body[9] else (0, 127)  # "1 to 1" means: no limits set
            zones.append((body[6], group, sample, name, (low, high, struct.unpack("b", body[4:5])[0], first, end)))
        elif kind == 2:
            groups.append(name)
        elif kind == 3:
            folder, file = (part.split(b"\0")[0].decode("utf8", "replace") for part in (body[80:336], body[336:592]))
            samples.append((name, str(Path(folder) / file)))
        at += 84 + size
    return [(note, groups[g] if 0 <= g < len(groups) else "", f"{name} {samples[s][0]}", (*zone, samples[s][1]))
            for note, g, s, name, zone in zones if 0 <= s < len(samples)]


def names():
    clean = lambda path: re.sub(r"( Kit)?( v2)?$", "", path.stem)
    return ({clean(p): p for p in sorted(ACOUSTIC.glob("*.exs"))}, {clean(p): p for p in sorted(MACHINE.glob("*.exs"))})


def load(name):
    acoustic, machine = names()
    wanted = SHORT.get(name.strip().lower(), re.sub(r" kit$", "", name.strip(), flags=re.I)).lower()
    for found, table, extras in ((acoustic, ACOUSTIC_LANES, EXTRAS), (machine, MACHINE_LANES, [])):
        path = next((p for n, p in found.items() if n.lower() == wanted), None)
        if path:
            break
    else:
        raise SystemExit(f'no kit "{name}" on this Mac; kits.py lists them. Nothing made')
    rows = [row for file in [path, *extras] if file.is_file() for row in read_exs(file)]
    lanes = {}
    for lane, (note, stored, word) in table.items():
        zones = sorted(zone for n, group, label, zone in rows if n == stored and re.search(word, label, re.I)
                       and (table is MACHINE_LANES or HAT_OPENNESS.get(lane, "") in group))
        if zones:
            lanes[lane] = (note, zones)
    return Kit(re.sub(r" v2$", "", path.stem), lanes, table is ACOUSTIC_LANES)


def main():
    if len(sys.argv) > 1:
        kit = load(sys.argv[1])
        print(kit.name, "(played by a drummer)" if kit.acoustic else "(machine)")
        for lane in kit.lanes:
            print(f"  {lane:<11} {kit.note(lane)}")
        return
    for title, found in zip(("Played by a drummer (Drum Kit Designer)", "Machine (sampler)"), names()):
        print(title)
        for name in found:
            print(f"  {name}: {' '.join(load(name).lanes)}")


if __name__ == "__main__":
    main()
