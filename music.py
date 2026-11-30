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
            "duration": round(len(pcm) / SR, 3)}


def snap_cuts(cuts, beats, media_by_id, goal, beats_per_cut):
    """Re-time cuts so every cut boundary lands exactly on a beat. Cut i spans k beats (k from the mode's
    pattern), reduced when its source clip has less room. Returns the original cuts when it cannot fit."""
    if not beats or len(beats) < 4: return cuts
    period = (beats[-1] - beats[0]) / (len(beats) - 1)
    bt = lambda j: beats[0] + j * period          # beat grid, extrapolated beyond the analysed span
    out, t, j = [], 0.0, 0
    for i, c in enumerate(cuts):
        room = media_by_id[c["arquivo"]]["duration"] - c["inicio"]
        k = beats_per_cut[i % len(beats_per_cut)]
        while k > 1 and bt(j + k) - t > room: k -= 1
        dur = bt(j + k) - t
        if dur > room or dur < 0.2: continue       # this clip cannot hold even one beat from here
        if t + dur > goal + 1e-3:
            dur = goal - t
            if dur < period * 0.75: break
        out.append({**c, "duracao": round(dur, 3), "batidas": k})
        t += dur; j += k
        if t >= goal - 1e-3: break
    return out if out and t >= goal * 0.85 else cuts
