"""CENA Direction: the narrative layer that decides *why* each shot gets a treatment — and when it gets none.

* shot_stats(): one cheap FFmpeg read per cut (64×36, 5 fps, ≤ 2 s) → exposure, contrast, saturation and the
  original camera movement (global shift between frames, insensitive to light flicker from LED walls).
* assign_roles(): each cut gets a narrative role (gancho, contexto, desenvolvimento, crescendo, climax,
  respiro, encerramento) from its position in the film and, with a soundtrack, from the music's energy.
* match_exposure(): per-clip gamma that brings every shot to the film's median exposure before the look,
  protecting highlights (gamma only moves the mid-tones; LED colours are never re-balanced).
"""
import math

ROLES = ["gancho", "contexto", "desenvolvimento", "valorizacao", "crescendo", "climax", "respiro", "encerramento"]
ROLE_PT = {"gancho": "gancho", "contexto": "contexto", "desenvolvimento": "desenvolvimento", "valorizacao": "valorização técnica",
           "crescendo": "crescendo", "climax": "clímax", "respiro": "respiro", "encerramento": "encerramento"}
W, H, RATE = 64, 36, 5


def shot_stats(run, path, start, dur):
    """Measured look and camera movement of one shot. Returns None when the read fails."""
    span = max(0.6, min(2.0, dur))
    try:
        raw = run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-ss", f"{max(0.0, start):.3f}", "-t", f"{span:.3f}",
                   "-i", str(path), "-vf", f"fps={RATE},scale={W}:{H}:flags=area", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"], 60)
    except Exception:
        return None
    size = W * H * 3
    frames = [raw[i:i + size] for i in range(0, len(raw) - size + 1, size)]
    if not frames: return None
    mid = frames[len(frames) // 2]
    lum, sat = [], 0.0
    for i in range(0, size, 3):
        r, g, b = mid[i], mid[i + 1], mid[i + 2]
        lum.append(0.299 * r + 0.587 * g + 0.114 * b)
        hi, lo = max(r, g, b), min(r, g, b)
        sat += (hi - lo) / hi if hi else 0
    n = W * H
    mean = sum(lum) / n
    std = math.sqrt(sum((v - mean) ** 2 for v in lum) / n)
    shift = camera_shift(frames)
    return {"brilho": round(mean, 1), "contraste": round(std, 1), "saturacao": round(100 * sat / n, 1),
            "deslocamento": round(shift, 3), "camera": "moving" if shift >= 0.7 else "static"}


def _gray(frame):
    g = [0.299 * frame[i] + 0.587 * frame[i + 1] + 0.114 * frame[i + 2] for i in range(0, len(frame), 3)]
    m = sum(g) / len(g)
    sd = math.sqrt(sum((v - m) ** 2 for v in g) / len(g)) or 1.0
    return [(v - m) / sd for v in g]  # normalized: brightness/contrast flicker (LED, strobes) is not movement


def camera_shift(frames, radius=2):
    """Consistent global shift (pixels of a 64-px-wide frame per 0.2 s): the best alignment of each pair of
    frames, searched over ±radius pixels, averaged as a vector — a pan, travelling or drone move keeps its
    direction, while flicker or people moving inside a locked-off frame produce small, random shifts."""
    if len(frames) < 2: return 0.0
    grays = [_gray(f) for f in frames]
    sx = sy = 0.0; pairs = 0
    for a, b in zip(grays, grays[1:]):
        best, best_err = (0, 0), None
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                err, cnt = 0.0, 0
                for y in range(radius, H - radius, 2):
                    ra, rb = y * W, (y + dy) * W
                    for x in range(radius, W - radius, 2):
                        err += abs(a[ra + x] - b[rb + x + dx]); cnt += 1
                err /= cnt
                if best_err is None or err < best_err - 1e-6 or (abs(err - best_err) <= 1e-6 and abs(dx) + abs(dy) < abs(best[0]) + abs(best[1])):
                    best, best_err = (dx, dy), err
        sx += best[0]; sy += best[1]; pairs += 1
    return math.hypot(sx / pairs, sy / pairs)


def shot_score(st):
    """Technical appeal of a shot for the hook and the climax: good exposure, contrast and colour (LED)."""
    if not st: return 0.0
    exposure = 1 - abs(st["brilho"] - 115) / 115
    return round(4 * exposure + st["contraste"] / 18 + st["saturacao"] / 30, 3)


def assign_roles(cuts, energy=None, climax_start=None):
    """Narrative role per cut (mutates cuts: 'papel'). AI-provided valid roles are kept."""
    n = len(cuts)
    total = sum(c["duracao"] for c in cuts) or 1
    t, out = 0.0, []
    if climax_start is None: climax_start = total * 0.62
    climax_end = climax_start + max(2.0, total * 0.22)
    for i, c in enumerate(cuts):
        mid = t + c["duracao"] / 2
        if c.get("papel") in ROLES: role = c["papel"]
        elif i == 0: role = "gancho"
        elif i == n - 1: role = "encerramento"
        elif i == n - 2 and n >= 5: role = "respiro"
        elif i == 1 and n >= 5: role = "contexto"
        elif climax_start <= mid <= climax_end: role = "climax"
        elif mid < climax_start and mid >= climax_start - max(2.0, total * 0.18): role = "crescendo"
        elif "equip" in (c.get("intencao") or "").lower() or "detalhe" in (c.get("intencao") or "").lower(): role = "valorizacao"
        else: role = "desenvolvimento"
        c["papel"] = role
        out.append(role)
        t += c["duracao"]
    return out


def match_exposure(stats, strength=0.7):
    """Per-shot gamma towards the film's median exposure (clamped; None for shots without stats)."""
    vals = sorted(s["brilho"] for s in stats if s)
    if not vals: return [None] * len(stats)
    target = min(150.0, max(85.0, vals[len(vals) // 2]))
    out = []
    for s in stats:
        if not s or s["brilho"] <= 2: out.append(None); continue
        b, tg = s["brilho"] / 255, target / 255
        g = math.log(b) / math.log(tg)          # eq gamma: out = in^(1/g)
        g = 1 + (g - 1) * strength
        g = max(0.82, min(1.35, g))
        out.append(round(g, 3) if abs(g - 1) >= 0.03 else None)
    return out
