"""CENA Creative Engine: turns an edit plan into a directed film.

Per cut: camera motion (push-in, pull-out, pans, punch), transition into the next cut (xfade), speed
(real slow motion only when the source has ≥ 48 fps), kinetic text. Globally: beat-synced cut lengths when
a soundtrack exists, mode finishing (letterbox, vignette, grain), and a branded end card.

The treatment comes from the AI Director when it proposes one (validated against the vocabulary below),
otherwise from a deterministic per-mode visual grammar. Everything renders with stock FFmpeg filters
(zoompan, xfade, drawtext, vignette, noise) — no GPU, no AVX requirement.
"""
import math
import shutil
from pathlib import Path
import subprocess
import textwrap

MOTIONS = {"static", "push_in", "pull_out", "pan_left", "pan_right", "punch"}
# Transitions used by the grammars, in FFmpeg xfade names (filtered at runtime by what the build supports).
TRANSITIONS = {"cut", "fade", "fadeblack", "fadewhite", "dissolve", "smoothleft", "smoothright", "smoothup",
               "slideleft", "slideup", "circleopen", "zoomin", "pixelize", "wipeleft", "radial", "hblur"}
TEXT_ANIMS = {"rise", "slide", "pop"}
PT = {"fade": "fusão", "fadeblack": "fusão no preto", "fadewhite": "flash branco", "dissolve": "dissolve",
      "smoothleft": "deslize", "smoothright": "deslize", "smoothup": "deslize", "slideleft": "empurrar", "slideup": "empurrar",
      "circleopen": "íris", "zoomin": "zoom", "pixelize": "pixelização", "wipeleft": "cortina", "radial": "radial", "hblur": "desfoque"}

# Direction grammar. Transitions are chosen by *class* with a target distribution per mode (most boundaries are
# motivated hard cuts), and the narrative role of each cut overrides the distribution: a dissolve into the
# breath, a fade to black into the closing, hard cuts through the climax. Shot lengths come from the role
# (in beats when the music has a reliable pulse). Experimental effects (iris, pixelize, radial) are not used.
GRAMMAR = {
    "cinematic": {
        "mix": {"cut": 0.75, "motion": 0.15, "soft": 0.08, "impact": 0.02},
        "classes": {"motion": [("smoothleft", 0.5), ("smoothright", 0.5), ("smoothup", 0.45)],
                    "soft": [("dissolve", 0.6)], "impact": [("fadewhite", 0.12)]},
        "into": {"respiro": ("dissolve", 0.7), "encerramento": ("fadeblack", 0.6)},
        "beats": {"gancho": 4, "contexto": 8, "desenvolvimento": 4, "valorizacao": 4, "crescendo": 2, "climax": 2, "respiro": 8, "encerramento": 8},
        "seconds": {"gancho": 1.0, "contexto": 1.3, "desenvolvimento": 1.0, "valorizacao": 1.1, "crescendo": 0.75, "climax": 0.65, "respiro": 1.5, "encerramento": 1.4},
        "moves": {"gancho": ["push_in"], "contexto": ["pull_out", "static"], "desenvolvimento": ["push_in", "pan_right", "static", "pan_left"],
                  "valorizacao": ["push_in"], "crescendo": ["push_in", "pan_left", "pan_right"], "climax": ["static", "push_in"],
                  "respiro": ["static"], "encerramento": ["pull_out"]},
        "zoom": 0.06, "slowmo_roles": {"respiro", "valorizacao", "climax"}, "text_anim": "rise",
        "finish": {"letterbox": True, "vignette": True, "grain": 4}, "look": "Cinematic Contrast",
    },
    "commercial": {
        "mix": {"cut": 0.70, "motion": 0.20, "soft": 0.10, "impact": 0.0},
        "classes": {"motion": [("smoothleft", 0.35), ("smoothright", 0.35), ("slideup", 0.35)], "soft": [("fade", 0.3)], "impact": [("fade", 0.3)]},
        "into": {"encerramento": ("fade", 0.4)},
        "beats": {"gancho": 4, "contexto": 8, "desenvolvimento": 4, "valorizacao": 8, "crescendo": 4, "climax": 4, "respiro": 8, "encerramento": 8},
        "seconds": {"gancho": 1.0, "contexto": 1.2, "desenvolvimento": 1.0, "valorizacao": 1.3, "crescendo": 0.9, "climax": 0.9, "respiro": 1.3, "encerramento": 1.3},
        "moves": {"gancho": ["push_in"], "contexto": ["static"], "desenvolvimento": ["static", "push_in"], "valorizacao": ["push_in"],
                  "crescendo": ["push_in", "static"], "climax": ["static", "push_in"], "respiro": ["static"], "encerramento": ["static"]},
        "zoom": 0.05, "slowmo_roles": set(), "text_anim": "slide",
        "finish": {"letterbox": False, "vignette": True, "grain": 0}, "look": "Natural",
    },
    "social": {
        "mix": {"cut": 0.65, "motion": 0.20, "soft": 0.0, "impact": 0.15},
        "classes": {"motion": [("slideleft", 0.2), ("zoomin", 0.25), ("smoothup", 0.2)], "soft": [("fade", 0.2)], "impact": [("fadewhite", 0.12)]},
        "into": {"respiro": ("fade", 0.25)},
        "beats": {"gancho": 2, "contexto": 4, "desenvolvimento": 2, "valorizacao": 2, "crescendo": 1, "climax": 1, "respiro": 4, "encerramento": 4},
        "seconds": {"gancho": 0.8, "contexto": 1.0, "desenvolvimento": 0.8, "valorizacao": 0.9, "crescendo": 0.6, "climax": 0.5, "respiro": 1.2, "encerramento": 1.2},
        "moves": {"gancho": ["punch"], "contexto": ["pull_out"], "desenvolvimento": ["push_in", "pan_left", "pan_right"], "valorizacao": ["push_in"],
                  "crescendo": ["punch", "push_in"], "climax": ["punch", "static"], "respiro": ["push_in"], "encerramento": ["pull_out"]},
        "zoom": 0.10, "slowmo_roles": {"respiro", "climax"}, "text_anim": "pop",
        "finish": {"letterbox": False, "vignette": False, "grain": 0}, "look": "Cinematic Contrast",
    },
}
STYLE_TO_MODE = {"Cinematográfico": "cinematic", "Behind the Scenes": "cinematic", "Equipment Showcase": "cinematic",
                 "Minimalista Premium": "cinematic", "Institucional premium": "commercial", "Comercial Ads": "commercial",
                 "High Energy": "social", "Technology Motion": "social"}
FPS = 30


# ------------------------------------------------------------------ capabilities
_XFADE = None


def xfade_transitions():
    """Transitions supported by this FFmpeg build (parsed once)."""
    global _XFADE
    if _XFADE is None:
        try:
            out = subprocess.run(["ffmpeg", "-hide_banner", "-h", "filter=xfade"], capture_output=True, text=True, timeout=20).stdout
            names = set()
            grab = False
            for line in out.splitlines():
                if "transition" in line and "set cross fade transition" in line: grab = True; continue
                if grab:
                    parts = line.split()
                    if len(parts) >= 2 and parts[1].lstrip("-").isdigit(): names.add(parts[0])
                    elif parts and parts[0].startswith("duration"): break
            _XFADE = names or {"fade", "fadeblack", "fadewhite", "dissolve", "slideleft", "slideup", "wipeleft"}
        except Exception:
            _XFADE = {"fade"}
    return _XFADE


_FONTS = {}


def font(style="Bold"):
    """Inter (if installed) or DejaVu Sans Bold, resolved through fontconfig."""
    if style not in _FONTS:
        path = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if shutil.which("fc-match"):
            try:
                got = subprocess.run(["fc-match", "-f", "%{file}", f"Inter:style={style}"], capture_output=True, text=True, timeout=10).stdout
                if "nter" in got: path = got
            except Exception: pass
        _FONTS[style] = path
    return _FONTS[style]


# ------------------------------------------------------------------ treatment
def mode_of(project):
    req = (project.get("auto_request") or {}).get("mode")
    return req if req in GRAMMAR else STYLE_TO_MODE.get(project.get("style"), "cinematic")


def slowmo_speed(fps):
    """Playback speed for real slow motion at 30 fps output, by source frame rate (no duplicated frames)."""
    if fps >= 100: return 0.4
    if fps >= 58: return 0.5
    if fps >= 46: return 0.625
    return 1.0


def _pick_class(mix, counts, n_done):
    """Error diffusion: the class furthest below its target share so far (deterministic, not cyclic)."""
    return max(mix, key=lambda k: (mix[k] * (n_done + 1) - counts.get(k, 0), mix[k]))


def treat(plan, mode, media, music=None, stats=None, out_size=None):
    """Direct every cut (keeping valid AI choices): role, digital move (only on locked-off shots with enough
    resolution), transition by class distribution and role, real slow motion by fps. Mutates and returns plan."""
    from direction import assign_roles, ROLES
    import music as musiclib
    g = GRAMMAR[mode]
    supported = xfade_transitions() | {"cut"}
    by_id = {m["id"]: m for m in media}
    cuts = plan["cortes"]
    stats = stats or [None] * len(cuts)
    total = sum(c["duracao"] for c in cuts)
    energy = strong = None
    if music:
        _, strong_l, energy = musiclib.looped(music, total)
        strong = set(round(b, 1) for b in strong_l)
    assign_roles(cuts, energy, musiclib.climax_window(energy, total) if energy else None)
    t, prev_motion, counts, done = 0.0, None, {}, 0
    for i, c in enumerate(cuts):
        last = i == len(cuts) - 1
        role = c["papel"]
        src = by_id[c["arquivo"]]
        st = stats[i] if i < len(stats) else None
        if st: c["camera"] = st["camera"]
        # Digital move: AI choice when valid, else the role's options; never on a shot that already moves
        # (gimbal, drone, travelling) and never when upscaling would soften a low-resolution source.
        opts = g["moves"].get(role, ["static"])
        m = c.get("movimento") if c.get("movimento") in MOTIONS else opts[i % len(opts)]
        if m == prev_motion and m != "static" and len(opts) > 1: m = opts[(i + 1) % len(opts)]
        if c.get("camera") == "moving": m = "static"
        if out_size:
            short_src = min(src.get("width") or 0, src.get("height") or 0) or 10 ** 6
            if short_src < min(out_size) * 0.95: m = "static"
        # Transition into the next cut.
        if last:
            tr, td = "cut", 0.0
        else:
            nxt = cuts[i + 1].get("papel") if i + 1 < len(cuts) else None
            if nxt is None:  # roles are assigned for all cuts above; defensive
                nxt = "desenvolvimento"
            ai = c.get("transicao")
            boundary = round(t + c["duracao"], 1)
            if ai in TRANSITIONS:
                tr = ai; td = 0.0 if ai == "cut" else dict(sum(g["classes"].values(), [])).get(ai, 0.4)
            elif nxt in g["into"]:
                tr, td = g["into"][nxt]
            elif role == "climax" and nxt == "climax":
                tr, td = "cut", 0.0                      # the climax is cut on the beat, no softening
            else:
                cls = _pick_class(g["mix"], counts, done)
                if cls == "cut": tr, td = "cut", 0.0
                else:
                    pool = g["classes"][cls]
                    tr, td = pool[(i + counts.get(cls, 0)) % len(pool)]
                counts[cls] = counts.get(cls, 0) + 1
            if strong and boundary in strong and mode != "commercial" and tr not in ("dissolve", "fadeblack"):
                # A strong beat is a motivated hard cut; the single drop into the climax may flash.
                tr, td = ("fadewhite", 0.12) if (nxt == "climax" and role != "climax" and g["mix"].get("impact")) else ("cut", 0.0)
            if tr not in supported: tr, td = ("fade", td or 0.3) if tr != "cut" else ("cut", 0.0)
            td = min(td, c["duracao"] / 2.5, cuts[i + 1]["duracao"] / 2.5)
            if td < 0.1: tr, td = "cut", 0.0
            done += 1
        # Speed: real slow motion only from high-frame-rate sources, on the roles that breathe or peak.
        speed = 1.0
        wants = c.get("velocidade") not in (None, 1, 1.0) or role in g["slowmo_roles"]
        if wants and not last and i:
            speed = slowmo_speed(src.get("fps", 30))
        c.update(movimento=m, transicao=tr, dur_transicao=round(td, 3), velocidade=speed,
                 texto_anim=c.get("texto_anim") if c.get("texto_anim") in TEXT_ANIMS else g["text_anim"])
        prev_motion = m
        t += c["duracao"]
    plan["tratamento"] = {"modo": mode, "finish": g["finish"], "musica": bool(music),
                          "bpm": (music or {}).get("bpm"), "zoom": g["zoom"]}
    return plan


def describe(plan):
    """One-line human summary of the treatment, for the agent report."""
    cuts = plan["cortes"]
    trans = [c["transicao"] for c in cuts[:-1] if c.get("transicao") != "cut"]
    moves = [c["movimento"] for c in cuts if c.get("movimento") != "static"]
    slow = sum(1 for c in cuts if (c.get("velocidade") or 1) < 1)
    parts = [f"{len(moves)} movimentos de câmera", f"{len(trans)} transições ({', '.join(sorted({PT.get(x, x) for x in trans}))})" if trans else "cortes secos"]
    if slow: parts.append(f"{slow} câmera(s) lenta(s)")
    kept = sum(1 for c in cuts if c.get("camera") == "moving")
    if kept: parts.append(f"{kept} plano(s) com movimento original preservado")
    if plan.get("tratamento", {}).get("bpm"): parts.append(f"cortes na batida a {plan['tratamento']['bpm']} BPM")
    return ", ".join(parts)


# ------------------------------------------------------------------ filters
def motion_filter(m, w, h, frames, zoom=0.08):
    """Camera move with zoompan. The input is supersampled (see render) so the move stays sharp and smooth;
    eased curves avoid the mechanical constant-speed look."""
    F = max(1, frames - 1)
    common = f":d=1:s={w}x{h}:fps={FPS}"
    center = "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    ease = f"(0.5-0.5*cos(PI*on/{F}))"           # ease-in-out 0→1
    z = zoom
    if m == "push_in":  return f",zoompan=z='1+{z}*{ease}':{center}{common}"
    if m == "pull_out": return f",zoompan=z='{1 + z}-{z}*{ease}':{center}{common}"
    if m == "punch":    return f",zoompan=z='1+{z * 1.4}*min(1,on/4)-{z * 0.4}*on/{F}':{center}{common}"
    if m == "pan_right": return f",zoompan=z='{1 + z}':x='(iw-iw/zoom)*{ease}':y='ih/2-(ih/zoom/2)'{common}"
    if m == "pan_left":  return f",zoompan=z='{1 + z}':x='(iw-iw/zoom)*(1-{ease})':y='ih/2-(ih/zoom/2)'{common}"
    return ""


def text_layout(text, w, h, anim, style="SemiBold", base=None, max_lines=3):
    """Wrap by the real rendered width (font metrics), balanced, shrinking — never truncating — to fit.
    Returns (lines, size)."""
    from fontmetrics import fit
    size = base or max(18, w // (13 if anim == "pop" else 17))
    margin = 0.14 if anim == "slide" else 0.10
    lines, size = fit(font(style), text, w * (1 - 2 * margin), size, max_lines=max_lines, min_size=max(14, w // 40))
    return lines, size


def kinetic_text(prefix, lines, anim, w, h, dur, color, start=0.0, size=None, ypos=None, font_style="SemiBold", accent=True):
    """White type with a soft shadow (no coloured box), one drawtext per line so every line is centred
    (slide: left-aligned), and a small accent bar in the brand colour.
    rise: from below; slide: from the left; pop: fast fade with a small rise. `prefix`: path stem for the
    per-line text files."""
    from pathlib import Path as _P
    if not lines: return ""
    size = size or max(18, w // (13 if anim == "pop" else 17))
    spacing = max(4, int(size * 0.28))
    n = len(lines)
    block = n * size + (n - 1) * spacing
    cy = ypos if isinstance(ypos, (int, float)) else (0.5 if anim == "pop" else 0.72)
    top = int(h * cy - block / 2)
    T = 0.4 if anim != "pop" else 0.18
    out = max(0.12, min(0.3, dur / 4))
    a = f"if(lt(t,{start:.3f}),0,min(1,min((t-{start:.3f})/{T},max(0,({start + dur:.3f}-t)/{out}))))"
    ease = f"(1-pow(1-min(1,max(0,(t-{start:.3f})/{T})),3))"
    sh = max(1, size // 22)
    f = ""
    for k, line in enumerate(lines):
        tf = _P(f"{prefix}-{k}.txt"); tf.write_text(line, encoding="utf-8")
        ly = top + k * (size + spacing)
        if anim == "slide": x, y = f"w*0.14-(1-{ease})*w*0.06", f"{ly}"
        elif anim == "rise": x, y = "(w-tw)/2", f"{ly}+(1-{ease})*h*0.025"
        else: x, y = "(w-tw)/2", f"{ly}+(1-{ease})*h*0.012"
        f += (f",drawtext=fontfile='{font(font_style)}':textfile='{tf}':expansion=none:fontcolor=white:fontsize={size}"
              f":x='{x}':y='{y}':alpha='{a}':shadowcolor=black@0.55:shadowx={sh}:shadowy={sh}"
              f":borderw={max(1, size // 40)}:bordercolor=black@0.25")
    if accent:
        bw = int(w * 0.07); bar_h = max(2, h // 320); bar_y = top - max(8, int(size * 0.6))
        bx = int(w * 0.14) if anim == "slide" else (w - bw) // 2
        f += (f",drawbox=x={bx}:y={bar_y}:w={bw}:h={bar_h}:color=0x{color.lstrip('#')}@0.95:t=fill"
              f":enable='between(t,{start + T * 0.6:.3f},{start + dur - out:.3f})'")
    return f


def wrap(text, w, h, anim):
    """Backward-compatible helper: wrapped text only (real width, no truncation)."""
    return "\n".join(text_layout(text, w, h, anim)[0])


def finishing(finish, w, h, preview):
    f = ""
    if finish.get("letterbox") and w > h:
        bar = max(2, int((h - w / 2.39) / 2))
        f += f",drawbox=x=0:y=0:w=iw:h={bar}:color=black:t=fill,drawbox=x=0:y=ih-{bar}:w=iw:h={bar}:color=black:t=fill"
    if finish.get("vignette"): f += ",vignette=angle=PI/5"
    if finish.get("grain") and not preview: f += f",noise=alls={int(finish['grain'])}:allf=t"
    return f


# ------------------------------------------------------------------ timeline
def resolve(cuts, media):
    """Render manifest: the whole timeline resolved in integer frames before FFmpeg starts. Boundaries are
    quantized cumulatively (no drift); transitions are clamped to the source actually available — the source
    start moves earlier when a tail or slow motion needs more material, the transition is dropped only as a
    last resort — so what the UI, the music sync, the SFX and the render see is the same timeline."""
    by_id = {m["id"]: m for m in media}
    out, acc, prev = [], 0.0, 0
    for i, c in enumerate(cuts):
        m = by_id[c["arquivo"]]
        acc += c["duracao"]
        end = int(round(acc * FPS))
        dur_f = max(1, end - prev)
        last = i == len(cuts) - 1
        tr = "cut" if last else (c.get("transicao") or "cut")
        td_f = 0 if tr == "cut" else int(round((c.get("dur_transicao") or 0) * FPS))
        speed = c.get("velocidade") or 1.0
        start = c["inicio"]
        avail = m["duration"]
        def need(): return (dur_f + td_f) / FPS * speed
        if start + need() > avail:
            start = max(0.0, avail - need())          # take the extra material from before the cut
        while start + need() > avail + 1e-6 and td_f > 0:
            td_f -= 1                                 # still short: shorten the overlap
        if td_f < 3: tr, td_f = "cut", 0              # < 0.1 s is not a transition
        if start + need() > avail + 1e-6:             # source shorter than the cut itself (should not happen)
            dur_f = max(1, int((avail - start) / speed * FPS))
        out.append({"index": i, "arquivo": c["arquivo"], "inicio": round(start, 3), "start_frame": prev, "frames": dur_f,
                    "transicao": tr, "transicao_frames": td_f, "velocidade": speed, "movimento": c.get("movimento", "static"),
                    "papel": c.get("papel"), "camera": c.get("camera"), "gamma": (c.get("correcao") or {}).get("gamma"),
                    "texto": c.get("texto", ""), "texto_anim": c.get("texto_anim", "rise")})
        prev += dur_f
    return {"fps": FPS, "frames": prev, "duracao": round(prev / FPS, 3), "cortes": out}


# ------------------------------------------------------------------ render
BLOCK = 6  # segments per assembly pass (memory: decoders and filter buffers that coexist in one FFmpeg)


def _chain(run, items, out, threads, post_fc=None, extra_inputs=(), final_label=None, enc=None, total_f=None):
    """One FFmpeg pass joining items [(path, frames, (transition, transition_frames) into the next)].
    Hard cuts use concat, transitions xfade/acrossfade; every input decoder is limited to one thread."""
    inputs, fc = [], []
    for k, (path, _, _) in enumerate(items):
        inputs += ["-threads", "1", "-i", str(path)]
        fc.append(f"[{k}:v]settb=AVTB,setpts=PTS-STARTPTS[s{k}]")
        fc.append(f"[{k}:a]asetpts=PTS-STARTPTS[t{k}]")
    vcur, acur, acc = "[s0]", "[t0]", items[0][1]
    for i in range(1, len(items)):
        tr, tdf = items[i - 1][2]
        if tr == "cut" or tdf <= 0:
            fc.append(f"{vcur}{acur}[s{i}][t{i}]concat=n=2:v=1:a=1[v{i}][a{i}]")
            acc += items[i][1]
        else:
            td, off = tdf / FPS, (acc - tdf) / FPS
            fc.append(f"{vcur}[s{i}]xfade=transition={tr}:duration={td:.4f}:offset={off:.4f}[v{i}]")
            fc.append(f"{acur}[t{i}]acrossfade=d={td:.4f}:c1=tri:c2=tri[a{i}]")
            acc = acc - tdf + items[i][1]
        vcur, acur = f"[v{i}]", f"[a{i}]"
    vmap = vcur
    if post_fc:
        fc += post_fc(vcur, len(items))
        vmap = final_label
    graph = Path(out).with_suffix(".graph.txt"); graph.write_text(";".join(fc), encoding="utf-8")
    frames = total_f if total_f is not None else acc
    run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-filter_complex_threads", threads,
         *inputs, *extra_inputs, "-filter_complex_script", str(graph), "-map", vmap, "-map", acur,
         "-frames:v", str(frames), "-t", f"{frames / FPS:.4f}", *enc, str(out)], 3600)
    return acc


def render(ctx, p, project, plan, media, work, w, h, mode, threads, title_file=None):
    """Render the directed plan into work/joined.mp4 (video + original audio). Returns (path, seconds).
    Writes work/render_manifest.json and plan['manifest'] (the resolved timeline actually rendered)."""
    import json
    run, change, looks = ctx["run"], ctx["change"], ctx["looks"]
    cuts = plan["cortes"]
    by_id = {m["id"]: m for m in media}
    settings = project.get("sound_text") or {}
    color = settings.get("color", "#e53945")
    text_on = settings.get("text_enabled")
    preview = mode == "preview"
    zoom = (plan.get("tratamento") or {}).get("zoom", 0.08)
    man = resolve(cuts, media)
    (work / "render_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    plan["manifest"] = man
    title_dur = min(2.8, max(1.4, man["frames"] / FPS * 0.3))
    title_end = 0.15 + title_dur if title_file else 0.0
    seg_enc = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "24" if preview else "16", "-pix_fmt", "yuv420p",
               "-threads", threads, "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"]
    items = []
    for c in man["cortes"]:
        i = c["index"]; m = by_id[c["arquivo"]]
        L = c["frames"] + c["transicao_frames"]
        secs = L / FPS
        speed = c["velocidade"]
        src_secs = secs * speed
        moving = c["movimento"] != "static"
        # Supersample moving shots (zoompan works on whole pixels): sharper and without stair-stepping.
        ss = 1.5 if moving and not preview else (1.25 if moving else 1.0)
        sw, sh = int(w * ss) // 2 * 2, int(h * ss) // 2 * 2
        vf = f"scale={sw}:{sh}:force_original_aspect_ratio=increase:flags=lanczos,crop={sw}:{sh},setsar=1"
        if c.get("gamma"): vf += f",eq=gamma={c['gamma']}"           # shot matching before the look
        if speed != 1.0: vf += f",setpts={1 / speed:.4f}*PTS"
        vf += f",fps={FPS},tpad=stop_mode=clone:stop_duration=1" + (motion_filter(c["movimento"], w, h, L, zoom) if moving else "") + "," + looks[project["look"]]
        if text_on and c.get("texto") and not (title_file and c["start_frame"] / FPS < title_end):
            lines, size = text_layout(c["texto"], w, h, c["texto_anim"], "SemiBold")
            vf += kinetic_text(work / f"scene-{i:03d}", lines, c["texto_anim"], w, h, c["frames"] / FPS, color, start=0.05, size=size)
        dest = work / f"seg-{i:03d}.mkv"
        path = str(p / "originals" / m["id"])
        args = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-filter_threads", threads,
                "-threads", "1", "-ss", f"{c['inicio']:.3f}", "-t", f"{src_secs + 0.2:.3f}", "-i", path]
        # Ambient sound is never slowed down: it plays at normal speed under the slow-motion picture.
        if m["audio"]: args += ["-threads", "1", "-ss", f"{c['inicio']:.3f}", "-t", f"{secs + 0.2:.3f}", "-i", path]  # margin: an AAC seek delivers a little less (apad filled it with silence); atrim cuts exactly
        else: args += ["-f", "lavfi", "-t", f"{secs:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        af = f"aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{secs:.4f}"
        # Exact frame count by the filter (trim) and the file length by -t, which applies per stream: "-frames:v"
        # closed the file as soon as the video hit its limit and dropped the audio still buffered (~0.5 s per
        # segment), which concat then filled with silence — a hole in the ambient sound at every hard cut.
        args += ["-map", "0:v:0", "-map", "1:a:0", "-vf", vf + f",trim=end_frame={L},setpts=PTS-STARTPTS", "-af", af,
                 "-t", f"{L / FPS:.4f}", *seg_enc, str(dest)]
        run(args)
        items.append((dest, L, (c["transicao"], c["transicao_frames"])))
        change(p, progress=20 + int(50 * (i + 1) / len(man["cortes"])))
    # Assembly in blocks: at most BLOCK inputs per FFmpeg; block boundaries keep their transitions.
    mid_enc = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "24" if preview else "15", "-pix_fmt", "yuv420p",
               "-threads", threads, "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"]
    level = 0
    while len(items) > BLOCK:
        nxt = []
        for b in range(0, len(items), BLOCK):
            group = items[b:b + BLOCK]
            out = work / f"block-{level}-{b // BLOCK:03d}.mkv"
            frames = _chain(run, [(g[0], g[1], g[2]) for g in group[:-1]] + [(group[-1][0], group[-1][1], ("cut", 0))],
                            out, threads, enc=mid_enc)
            nxt.append((out, frames, group[-1][2]))
            for g in group:
                if g[0].name.startswith(("seg-", "block-")): g[0].unlink(missing_ok=True)
        items = nxt; level += 1
        change(p, progress=72 + min(8, 4 * level))
    total_f = man["frames"]
    total = total_f / FPS
    finish = plan.get("tratamento", {}).get("finish", {})
    end = project.get("end_card")
    extra_inputs = []
    E = min(2.4, max(1.2, total * 0.12)); st = total - E
    title_f = ""
    if title_file:
        # The opening title lives on the assembled film (not on the first shot): it survives short hook cuts.
        tl, tsize = text_layout(" ".join(Path(title_file).read_text(encoding="utf-8").split()), w, h, "rise", "Bold", base=max(20, w // 14))
        title_f = kinetic_text(work / "title", tl, "rise", w, h, title_dur, color, start=0.15, size=tsize, ypos=0.78, font_style="Bold")
    end_f = ""
    if end:
        if end.get("logo"): extra_inputs += ["-loop", "1", "-t", f"{E:.3f}", "-i", end["logo"]]
        else:
            end_f += kinetic_text(end["work"] / "endname", [end.get("name", "CENA")], "pop", w, h, E, end.get("color", color), start=st,
                                  size=max(22, w // 9), ypos=0.40, font_style="Black", accent=False)
        if end.get("cta"):
            cl, csize = text_layout(end["cta"], w, h, "rise", "Medium", base=max(16, w // 20), max_lines=2)
            end_f += kinetic_text(end["work"] / "endcard", cl, "rise", w, h, E, end.get("color", color), start=st + 0.25, size=csize,
                                  ypos=0.62, font_style="Medium")

    def post(vcur, n_inputs):
        fc = [f"{vcur}format=yuv420p{finishing(finish, w, h, preview)}{title_f}[vpost]"]
        if not end: return fc + ["[vpost]null[vout]"]
        fc.append(f"[vpost]drawbox=x=0:y=0:w=iw:h=ih:color=black@0.66:t=fill:enable='gte(t,{st:.3f})'[vdark]"); cur = "[vdark]"
        if end.get("logo"):
            lw = int(w * (0.42 if w < h else 0.24))
            fc.append(f"[{n_inputs}:v]scale={lw}:-1,format=rgba,fade=t=in:st=0:d=0.45:alpha=1,setpts=PTS+{st:.3f}/TB[logo]")
            fc.append(f"{cur}[logo]overlay=x=(W-w)/2:y=H*0.40-h/2:eof_action=pass[vlogo]"); cur = "[vlogo]"
        if end_f: fc.append(f"{cur}{end_f.lstrip(',')}[vend]"); cur = "[vend]"
        return fc + [f"{cur}null[vout]"]

    joined = work / "joined.mp4"
    enc = ["-c:v", "libx264", "-preset", "ultrafast" if preview else "veryfast", "-crf", "26" if preview else "20",
           "-pix_fmt", "yuv420p", "-threads", threads, "-c:a", "aac", "-ar", "48000", "-ac", "2"]
    _chain(run, items, joined, threads, post_fc=post, extra_inputs=extra_inputs, final_label="[vout]", enc=enc, total_f=total_f)
    for it in items: Path(it[0]).unlink(missing_ok=True)
    change(p, progress=85)
    return joined, total
