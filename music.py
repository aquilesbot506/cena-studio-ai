"""CENA Music: tempo and beat analysis of the soundtrack, pure Python (no numpy, no AVX).

The track is decoded by FFmpeg to 11 025 Hz mono; an onset-strength envelope is computed from log-energy
increases per hop (≈46 ms); tempo comes from the autocorrelation of that envelope (70–180 BPM); the beat
phase is the offset whose beat positions collect the most onset energy. Strong beats are the beats with the
highest onset strength (used for punch-ins and transitions). Results are approximate but deterministic.
"""
import array
import math

SR = 11025
HOP = 256
ALGO = "music-2"   # part of the cache key: bump when the analysis changes
MIN_CONFIDENCE = 0.35  # below this the track has no reliable pulse: the edit keeps its narrative timing


def analyze(run, path, max_seconds=240):
    raw = run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-t", str(max_seconds), "-i", str(path),
               "-ac", "1", "-ar", str(SR), "-f", "s16le", "pipe:1"], 120)
    pcm = array.array("h"); pcm.frombytes(raw[: len(raw) - len(raw) % 2])
    n = len(pcm) // HOP
    if n < 64: return None
    # Log energy per hop, then half-wave rectified difference = onset strength.
    energy = []
    for i in range(n):
        seg = pcm[i * HOP:(i + 1) * HOP]
        e = sum(x * x for x in seg[::4]) / (len(seg) / 4 or 1)
        energy.append(math.log10(e + 1.0))
    onset = [0.0] + [max(0.0, energy[i] - energy[i - 1]) for i in range(1, n)]
    mean = sum(onset) / n
    onset = [max(0.0, o - mean) for o in onset]
    fps = SR / HOP
    # Tempo: autocorrelation over plausible lags, weighted towards ~120 BPM (log-Gaussian prior).
    def ac(lag):
        return sum(onset[i] * onset[i - lag] for i in range(lag, n))
    lags = range(int(fps * 60 / 180), int(fps * 60 / 70) + 2)
    acs = {lag: ac(lag) for lag in lags}
    prior = lambda lag: math.exp(-0.5 * (math.log2((60 * fps / lag) / 120) / 0.9) ** 2)
    best_lag = max(acs, key=lambda lag: acs[lag] * prior(lag))
    if acs[best_lag] <= 0: return None
    # Sub-hop precision: parabolic interpolation around the autocorrelation peak.
    a, b, c = acs.get(best_lag - 1, acs[best_lag]), acs[best_lag], acs.get(best_lag + 1, acs[best_lag])
    den = a - 2 * b + c
    period = best_lag + (0.5 * (a - c) / den if den < 0 else 0.0)
    # Phase on the fractional grid: offset (in hops) that collects the most onset energy.
    def grid(off):
        k, total = 0, 0.0
        while True:
            i = int(round(off + k * period))
            if i >= n: return total
            total += onset[i]; k += 1
    phase = max((x / 4 for x in range(int(period * 4))), key=grid)
    # Refinement: snap each predicted beat to the strongest onset within ±1/4 period, then least-squares fit
    # beat_time = phase + k * period on those peaks (removes drift over long tracks).
    pts, k, w = [], 0, max(1, int(period / 4))
    while True:
        guess = int(round(phase + k * period))
        if guess >= n: break
        lo_i, hi_i = max(0, guess - w), min(n, guess + w + 1)
        peak = max(range(lo_i, hi_i), key=lambda i: onset[i])
        if onset[peak] > 0: pts.append((k, peak))
        k += 1
    if len(pts) >= 4:
        mk = sum(p[0] for p in pts) / len(pts); mi = sum(p[1] for p in pts) / len(pts)
        sxx = sum((p[0] - mk) ** 2 for p in pts)
        if sxx > 0:
            period = sum((p[0] - mk) * (p[1] - mi) for p in pts) / sxx
            phase = mi - period * mk
            while phase < 0: phase += period
    # Confidence (0-1): how far the tempo peak stands above the other lags, times the share of predicted beats
    # that found a real onset nearby.
    vals = sorted(acs.values())
    median = vals[len(vals) // 2] if vals else 0
    peak = max(1e-9, acs[best_lag])
    prominence = max(0.0, min(1.0, (peak - median) / peak))
    hits = len(pts) / max(1, k)
    confidence = round(prominence * hits, 3)
    beats, strengths, k = [], [], 0
    while True:
        i = int(round(phase + k * period))
        if i >= n: break
        beats.append(round((phase + k * period) / fps, 3)); strengths.append(onset[i]); k += 1
    cut = sorted(strengths, reverse=True)[max(0, len(strengths) // 4 - 1)] if strengths else 0
    strong = [bt for bt, st in zip(beats, strengths) if st >= cut and st > 0]
    # Energy curve per second (0–1), to find the most energetic section for the hook.
    per_sec = int(round(fps))
    curve = [sum(energy[i:i + per_sec]) / max(1, len(energy[i:i + per_sec])) for i in range(0, n, per_sec)]
    lo, hi = min(curve), max(curve)
    curve = [round((c - lo) / (hi - lo), 3) if hi > lo else 0.5 for c in curve]
    return {"bpm": round(60 * fps / period, 1), "beats": beats, "strong": strong, "energy": curve,
            "duration": round(len(pcm) / SR, 3), "confidence": confidence, "algo": ALGO}


def looped(info, until):
    """Beats/strong beats/energy as they are heard when the track loops (the mix uses -stream_loop -1):
    the analysed grid is repeated every `duration` seconds instead of being extrapolated."""
    d = info.get("duration") or 0
    if d <= 0: return info.get("beats", []), info.get("strong", []), info.get("energy", [])
    beats, strong, energy, k = [], [], [], 0
    while k * d < until + 1:
        beats += [round(b + k * d, 3) for b in info.get("beats", []) if b < d]
        strong += [round(b + k * d, 3) for b in info.get("strong", []) if b < d]
        energy += info.get("energy", [])
        k += 1
    return beats, strong, energy


def energy_at(energy, t):
    if not energy: return 0.5
    return energy[max(0, min(len(energy) - 1, int(t)))]


def climax_window(energy, total, width=None, earliest=0.6):
    """Start time of the climax: the most energetic window of the edit that starts in its second half
    (from `earliest` of the duration). A trailer peak in the first seconds belongs to the hook, never to the
    climax: a climax at the start leaves no crescendo and a long flat development after it."""
    if not energy or total <= 0: return None
    width = width or max(2, int(total * 0.2))
    n = int(total)
    if n <= width: return 0.0
    lo = min(int(total * earliest + 0.999), n - width)
    best = max(range(lo, n - width + 1), key=lambda s: sum(energy_at(energy, s + i) for i in range(width)))
    return float(best)


def snap_cuts(cuts, beats, media_by_id, goal, beats_per_cut):
    """Re-time cuts so every cut boundary lands exactly on a beat. Cut i spans k beats (beats_per_cut[i],
    cycled), reduced when its source clip has less room. `beats` must cover the whole edit (see looped()).
    The result always reaches the requested duration: the last cut is extended (or a short tail cut ends
    exactly at `goal`). Returns the original cuts when it cannot fit."""
    if not beats or len(beats) < 4: return cuts
    grid = [b for b in beats if b > 0.05]
    if not grid or grid[-1] < goal * 0.9: return cuts
    out, t, j = [], 0.0, -1
    for i, c in enumerate(cuts):
        room = media_by_id[c["arquivo"]]["duration"] - c["inicio"]
        k = beats_per_cut[i % len(beats_per_cut)]
        while k > 1 and (j + k >= len(grid) or grid[j + k] - t > room): k -= 1
        if j + k >= len(grid): break
        dur = grid[j + k] - t
        if dur > room or dur < 0.2: continue       # this clip cannot hold even one beat from here
        if t + dur > goal + 1e-3:
            dur = goal - t
            if dur < 0.6: break
        out.append({**c, "duracao": round(dur, 3), "batidas": k})
        t += dur; j += k
        if t >= goal - 1e-3: break
    if out and t < goal - 1e-3:
        last = out[-1]; room = media_by_id[last["arquivo"]]["duration"] - last["inicio"]
        extra = goal - t
        if last["duracao"] + extra <= room + 1e-6:
            last["duracao"] = round(last["duracao"] + extra, 3); t = goal
    return out if out and t >= goal - 0.05 else cuts


def soft_snap(cuts, beats, media_by_id, tolerance=0.25):
    """Narrative-first sync (Commercial): keep the editor's timing and only nudge each boundary to the nearest
    beat within ±tolerance seconds. Total length is preserved (the last boundary is not moved)."""
    if not beats or len(cuts) < 2: return cuts
    out = [dict(c) for c in cuts]
    t = 0.0
    for i in range(len(out) - 1):
        end = t + out[i]["duracao"]
        room = media_by_id[out[i]["arquivo"]]["duration"] - out[i]["inicio"]
        # The next cut grows when the boundary moves earlier: its clip must hold the extra material too,
        # otherwise validation would trim it later and the edit would lose length.
        room_next = media_by_id[out[i + 1]["arquivo"]]["duration"] - out[i + 1]["inicio"]
        # Nearest beat first; when the material cannot take it, the beat on the other side (within tolerance).
        for near in sorted((b for b in beats if abs(b - end) <= tolerance), key=lambda b: abs(b - end))[:2]:
            shift = near - end
            nxt = out[i + 1]["duracao"] - shift
            if 0 < out[i]["duracao"] + shift <= room and 0.6 <= nxt <= room_next:
                out[i]["duracao"] = round(out[i]["duracao"] + shift, 3)
                out[i + 1]["duracao"] = round(nxt, 3)
                break
        t += out[i]["duracao"]
    return out
