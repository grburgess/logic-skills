"""Is the beat grid locked to the music? Checked against the raw kick onsets, never against the grid itself
(a grid that only agrees with itself proves nothing)."""
import numpy as np

TOL = 0.04          # s: a kick this close to a beat is on it
LOCK_MIN = 0.6      # a real grid locks >= ~70 % of strong kicks; a wrong tempo ~25 %
IOI_MAX_DEV = 0.03  # kick IOI peak vs the beat period (or its 16th multiple)
SHARP_MIN = 0.8     # share of kicks within 0.2 of a sixteenth in the phase histogram
MIN_KICKS = 8


def lock_share(times, beats, tol=TOL):
    """Share of the times within tol of a beat."""
    times, beats = np.asarray(times, float), np.asarray(beats, float)
    if not len(times) or not len(beats):
        return 0.0
    return float(np.mean(np.min(np.abs(times[:, None] - beats[None, :]), axis=1) < tol))


def ioi_peak(kicks, P):
    """Most common interval between consecutive kicks within 0.6-2.4 beats (2.5 ms bins); P if there is none."""
    ioi = np.diff(kicks)
    ioi = ioi[(ioi > 0.6 * P) & (ioi < 2.4 * P)]
    if not len(ioi):
        return P
    h, e = np.histogram(ioi, bins=np.arange(0.6 * P, 2.4 * P, 0.0025))
    return float(e[np.argmax(h)] + 0.00125)


def phase_hist(kicks, downbeat, P, meter=4):
    """Kick positions in the bar in sixteenths (4 per beat): the 16-bin histogram (for 4/4) and the share of kicks
    within 0.2 sixteenth of an exact sixteenth (sharp peaks = right grid; smeared phases = wrong tempo)."""
    steps = 4 * meter
    pos = ((np.asarray(kicks) - downbeat) / (meter * P)) % 1.0 * steps
    hist = np.bincount(np.rint(pos).astype(int) % steps, minlength=steps)
    sharp = float(np.mean(np.abs(pos - np.rint(pos)) < 0.2)) if len(pos) else 0.0
    return hist, sharp


def grid_check(beats, downbeats, kicks, meter=4):
    """Kick lock within 40 ms, kick IOI peak vs 1 or 2 beats, and the kick phase histogram over the bar.
    ok when the kicks lock (>= 60 %) and their IOI matches 1 or 2 beats (within 3 %), or, for syncopated kicks,
    when they sit sharply on sixteenths, the downbeat sixteenth is among the busiest, and the IOI peak is a whole
    number of sixteenths (within 3 %). Returns the numbers, verdict "ok" / "suspect" and the reason."""
    beats, kicks = np.asarray(beats, float), np.asarray(kicks, float)
    if len(beats) < 2 or len(downbeats) == 0:
        return dict(verdict="suspect", reason="no grid to check")
    if len(kicks) < MIN_KICKS:
        return dict(verdict="suspect", reason=f"only {len(kicks)} strong kicks: too few to check the grid", kicks=int(len(kicks)))
    P = float(np.median(np.diff(beats)))
    lock = lock_share(kicks, beats)
    peak = ioi_peak(kicks, P)
    mult = 2 if abs(peak / (2 * P) - 1) < abs(peak / P - 1) else 1   # half-time kick: one kick every 2 beats
    dev = abs(peak / (mult * P) - 1)
    m16 = max(1, int(round(peak / (P / 4))))
    dev16 = abs(peak / (m16 * P / 4) - 1)
    hist, sharp = phase_hist(kicks, downbeats[0], P, meter)
    on_one = bool(hist[0] >= 0.5 * hist.max())
    out = dict(kicks=int(len(kicks)), lock=round(lock, 3), ioi_peak_beats=round(peak / P, 3), ioi_dev=round(dev, 4),
               ioi_dev16=round(dev16, 4), phase_hist=hist.tolist(), phase_sharp=round(sharp, 3))
    if lock >= LOCK_MIN and dev <= IOI_MAX_DEV:
        return dict(out, verdict="ok", reason=f"{lock:.0%} of strong kicks on a beat; kick IOI {peak / P:.2f} beats")
    if sharp >= SHARP_MIN and on_one and dev16 <= IOI_MAX_DEV:
        return dict(out, verdict="ok", reason=f"syncopated kicks: {sharp:.0%} sit on exact sixteenths, downbeat busy "
                                              f"({lock:.0%} on beats)")
    why = []
    if lock < LOCK_MIN:
        why.append(f"only {lock:.0%} of strong kicks within 40 ms of a beat")
    if dev > IOI_MAX_DEV:
        why.append(f"kick IOI peak {peak / P:.3f} beats is {dev:.1%} off {mult} beat(s)")
    if sharp < SHARP_MIN:
        why.append(f"kick phases smeared ({sharp:.0%} on sixteenths)")
    elif not on_one:
        why.append("no kicks on the downbeat sixteenth")
    return dict(out, verdict="suspect", reason="; ".join(why) or "kick evidence inconsistent")
