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

GRAMMAR = {
    "cinematic": {
        "transitions": [("dissolve", 0.6), ("cut", 0), ("fadeblack", 0.7), ("smoothleft", 0.5), ("cut", 0), ("circleopen", 0.6)],
        "motions": ["push_in", "pan_right", "pull_out", "push_in", "pan_left", "static"],
        "beats_per_cut": [4, 4, 2, 4, 8, 4], "text_anim": "rise", "slowmo_every": 3,
        "finish": {"letterbox": True, "vignette": True, "grain": 5}, "look": "Cinematic Contrast",
    },
    "commercial": {
        "transitions": [("smoothleft", 0.35), ("cut", 0), ("slideup", 0.35), ("fade", 0.3), ("cut", 0), ("smoothright", 0.35)],
        "motions": ["push_in", "static", "pan_right", "push_in", "pan_left", "static"],
        "beats_per_cut": [4, 4, 8, 4], "text_anim": "slide", "slowmo_every": 0,
        "finish": {"letterbox": False, "vignette": True, "grain": 0}, "look": "Natural",
    },
    "social": {
        "transitions": [("cut", 0), ("fadewhite", 0.15), ("cut", 0), ("zoomin", 0.25), ("slideleft", 0.2), ("cut", 0), ("pixelize", 0.2)],
        "motions": ["punch", "push_in", "pan_left", "punch", "pull_out", "pan_right"],
        "beats_per_cut": [2, 2, 1, 2, 4, 2], "text_anim": "pop", "slowmo_every": 4,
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


def treat(plan, mode, media, music=None):
    """Fill every cut's treatment (keeping valid AI-provided choices). Mutates and returns plan."""
    g = GRAMMAR[mode]
    supported = xfade_transitions() | {"cut"}
    by_id = {m["id"]: m for m in media}
    cuts = plan["cortes"]
    strong = set(round(b, 1) for b in (music or {}).get("strong", []))
    t, prev_motion = 0.0, None
    for i, c in enumerate(cuts):
        last = i == len(cuts) - 1
        # Motion: AI choice when valid, otherwise grammar; never the same move twice in a row.
        m = c.get("movimento") if c.get("movimento") in MOTIONS else g["motions"][i % len(g["motions"])]
        if i == 0: m = c.get("movimento") if c.get("movimento") in MOTIONS else ("punch" if mode == "social" else "push_in")
        if last and m in ("punch",): m = "pull_out"
        if m == prev_motion and m != "static":
            m = g["motions"][(i + 1) % len(g["motions"])]
        # Transition into the next cut.
        if last:
            tr, td = "cut", 0.0
        else:
            ai = c.get("transicao")
            tr, td = (ai, dict(g["transitions"]).get(ai, 0.4)) if ai in TRANSITIONS else g["transitions"][i % len(g["transitions"])]
            boundary = round(t + c["duracao"], 1)
            if music and boundary in strong and mode != "commercial":
                tr, td = ("cut", 0.0) if mode == "social" else ("fadewhite", 0.12)  # hit the drop
            if tr not in supported: tr, td = ("fade", td or 0.3) if tr != "cut" else ("cut", 0.0)
            td = min(td, c["duracao"] / 2.5, cuts[i + 1]["duracao"] / 2.5)
            if td < 0.08: tr, td = "cut", 0.0
        # Speed: real slow motion only when the clip has enough frames; never on the first or last cut.
        src = by_id[c["arquivo"]]
        speed = 1.0
        wants = c.get("velocidade") == 0.5 or (g["slowmo_every"] and i % g["slowmo_every"] == g["slowmo_every"] - 1)
        if wants and not last and i and src.get("fps", 30) >= 48: speed = 0.5
        c.update(movimento=m, transicao=tr, dur_transicao=round(td, 3), velocidade=speed,
                 texto_anim=c.get("texto_anim") if c.get("texto_anim") in TEXT_ANIMS else g["text_anim"])
        prev_motion = m
        t += c["duracao"]
    plan["tratamento"] = {"modo": mode, "finish": g["finish"], "musica": bool(music),
                          "bpm": (music or {}).get("bpm")}
    return plan


def describe(plan):
    """One-line human summary of the treatment, for the agent report."""
    cuts = plan["cortes"]
    trans = [c["transicao"] for c in cuts[:-1] if c.get("transicao") != "cut"]
    moves = [c["movimento"] for c in cuts if c.get("movimento") != "static"]
    slow = sum(1 for c in cuts if c.get("velocidade") == 0.5)
    parts = [f"{len(moves)} movimentos de câmera", f"{len(trans)} transições ({', '.join(sorted({PT.get(x, x) for x in trans}))})" if trans else "cortes secos"]
    if slow: parts.append(f"{slow} câmera(s) lenta(s)")
    if plan.get("tratamento", {}).get("bpm"): parts.append(f"cortes na batida a {plan['tratamento']['bpm']} BPM")
    return ", ".join(parts)


# ------------------------------------------------------------------ filters
def motion_filter(m, w, h, frames):
    """Camera move over a w×h frame (input already cover-scaled to w×h at 30 fps)."""
    F = max(1, frames - 1)
    common = f":d=1:s={w}x{h}:fps={FPS}"
    center = "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    if m == "push_in":  return f",zoompan=z='1+0.10*on/{F}':{center}{common}"
    if m == "pull_out": return f",zoompan=z='1.12-0.12*on/{F}':{center}{common}"
    if m == "punch":    return f",zoompan=z='1.0+0.16*min(1,on/4)-0.04*on/{F}':{center}{common}"
    if m == "pan_right": return f",zoompan=z='1.12':x='(iw-iw/zoom)*on/{F}':y='ih/2-(ih/zoom/2)'{common}"
    if m == "pan_left":  return f",zoompan=z='1.12':x='(iw-iw/zoom)*(1-on/{F})':y='ih/2-(ih/zoom/2)'{common}"
    return ""


def kinetic_text(textfile, anim, w, h, dur, color, start=0.0, size=None, ypos=None, font_style="Bold"):
    """Animated drawtext: rise (from below), slide (from the left), pop (fast fade + small rise)."""
    size = size or max(18, w // (12 if anim == "pop" else 16))
    y0 = ypos or ("(h-th)/2" if anim == "pop" else "h*0.70-th/2")
    T = 0.35 if anim != "pop" else 0.18
    out = max(0.12, min(0.3, dur / 4))
    a = f"if(lt(t,{start}),0,min(1,min((t-{start})/{T},max(0,({start + dur}-t)/{out}))))"
    ease = f"(1-pow(1-min(1,max(0,(t-{start})/{T})),3))"
    if anim == "slide":
        x, y = f"w*0.07-(1-{ease})*w*0.35", y0
    elif anim == "rise":
        x, y = "(w-tw)/2", f"{y0}+(1-{ease})*h*0.04"
    else:
        x, y = "(w-tw)/2", f"{y0}+(1-{ease})*h*0.015"
    pad = max(6, w // 60)
    return (f",drawtext=fontfile='{font(font_style)}':textfile='{textfile}':expansion=none:fontcolor=white:fontsize={size}"
            f":x='{x}':y='{y}':alpha='{a}':box=1:boxcolor=0x{color.lstrip('#')}@0.88:boxborderw={pad}:line_spacing={pad // 2}")


def wrap(text, w, h, anim):
    width = 18 if anim == "pop" else (24 if w < h else 36)
    return "\n".join(textwrap.wrap(" ".join(str(text).split()), width=width)[:3])


def finishing(finish, w, h, preview):
    f = ""
    if finish.get("letterbox") and w > h:
        bar = max(2, int((h - w / 2.39) / 2))
        f += f",drawbox=x=0:y=0:w=iw:h={bar}:color=black:t=fill,drawbox=x=0:y=ih-{bar}:w=iw:h={bar}:color=black:t=fill"
    if finish.get("vignette"): f += ",vignette=angle=PI/5"
    if finish.get("grain") and not preview: f += f",noise=alls={int(finish['grain'])}:allf=t"
    return f


# ------------------------------------------------------------------ render
def render(ctx, p, project, plan, media, work, w, h, mode, threads, title_file=None):
    """Render the directed plan into work/joined.mp4 (video + original audio). Returns the path."""
    run, change, looks = ctx["run"], ctx["change"], ctx["looks"]
    cuts = plan["cortes"]
    by_id = {m["id"]: m for m in media}
    settings = project.get("sound_text") or {}
    color = settings.get("color", "#e53945")
    text_on = settings.get("text_enabled")
    preview = mode == "preview"
    seg_enc = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "26" if preview else "17", "-pix_fmt", "yuv420p",
               "-threads", threads, "-c:a", "aac", "-ar", "48000", "-ac", "2"]
    lengths, segs = [], []
    for i, c in enumerate(cuts):
        m = by_id[c["arquivo"]]
        td = c.get("dur_transicao", 0.0) if i < len(cuts) - 1 else 0.0
        speed = c.get("velocidade", 1.0) or 1.0
        L = c["duracao"] + td
        need = L * speed
        if c["inicio"] + need > m["duration"]:  # not enough source for the overlap or slow motion
            speed = 1.0; need = L
            if c["inicio"] + need > m["duration"]:
                td = max(0.0, m["duration"] - c["inicio"] - c["duracao"]); L = c["duracao"] + td; need = L
            c["dur_transicao"] = round(td, 3); c["velocidade"] = speed
            if td < 0.08 and i < len(cuts) - 1: c["transicao"], c["dur_transicao"] = "cut", 0.0
        frames = int(round(L * FPS))
        vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
        if speed != 1.0: vf += f",setpts={1 / speed}*PTS"
        vf += f",fps={FPS}" + motion_filter(c.get("movimento", "static"), w, h, frames) + "," + looks[project["look"]]
        if i == 0 and title_file:
            vf += kinetic_text(title_file, "rise", w, h, min(2.8, L), color, start=0.15, size=max(18, w // 16),
                               ypos="h*0.78-th/2", font_style="Black")
        if text_on and c.get("texto") and not (i == 0 and title_file):
            tf = work / f"scene-{i:03d}.txt"; tf.write_text(wrap(c["texto"], w, h, c.get("texto_anim", "rise")), encoding="utf-8")
            vf += kinetic_text(tf, c.get("texto_anim", "rise"), w, h, c["duracao"], color, start=0.05)
        dest = work / f"seg-{i:03d}.mp4"
        args = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-filter_threads", threads,
                "-ss", str(c["inicio"]), "-t", f"{need:.3f}", "-i", str(p / "originals" / m["id"])]
        if not m["audio"]: args += ["-f", "lavfi", "-t", f"{need:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
        af = "aresample=48000,aformat=channel_layouts=stereo" + (",atempo=0.5" if speed == 0.5 else "") + f",apad,atrim=0:{L:.3f}"
        args += ["-map", "0:v:0", "-map", "0:a:0" if m["audio"] else "1:a:0", "-vf", vf, "-af", af,
                 "-t", f"{L:.3f}", *seg_enc, str(dest)]
        run(args)
        segs.append(dest); lengths.append(L)
        change(p, progress=20 + int(55 * (i + 1) / len(cuts)))
    # Assembly: xfade/acrossfade chain, finishing and end card, one final encode.
    joined = work / "joined.mp4"
    inputs, fc = [], []
    for k, s in enumerate(segs):
        inputs += ["-i", str(s)]
        # Same time base everywhere: xfade refuses mixed bases (concat outputs AVTB).
        fc.append(f"[{k}:v]settb=AVTB,setpts=PTS-STARTPTS[s{k}]")
        fc.append(f"[{k}:a]asetpts=PTS-STARTPTS[t{k}]")
    vcur, acur, acc = "[s0]", "[t0]", lengths[0]
    for i in range(1, len(segs)):
        c = cuts[i - 1]
        tr, td = c.get("transicao", "cut"), c.get("dur_transicao", 0.0)
        if tr == "cut" or td < 0.08:
            # Hard cut: exact concatenation (a 1-frame xfade truncates the chain in FFmpeg 5.x).
            fc.append(f"{vcur}{acur}[s{i}][t{i}]concat=n=2:v=1:a=1[v{i}][a{i}]")
            acc += lengths[i]
        else:
            off = acc - td
            fc.append(f"{vcur}[s{i}]xfade=transition={tr}:duration={td:.3f}:offset={off:.3f}[v{i}]")
            fc.append(f"{acur}[t{i}]acrossfade=d={td:.3f}:c1=tri:c2=tri[a{i}]")
            acc = acc - td + lengths[i]
        vcur, acur = f"[v{i}]", f"[a{i}]"
    total = acc
    finish = plan.get("tratamento", {}).get("finish", {})
    post = "format=yuv420p" + finishing(finish, w, h, preview)
    end = project.get("end_card")
    extra_inputs = []
    if end:
        E = min(2.4, max(1.2, total * 0.12))
        st = total - E
        post += (f",drawbox=x=0:y=0:w=iw:h=ih:color=black@0.62:t=fill:enable='gte(t,{st:.3f})'")
        if end.get("logo"):
            li = len(segs)
            extra_inputs += ["-loop", "1", "-t", f"{E:.3f}", "-i", end["logo"]]
            lw = int(w * (0.42 if w < h else 0.24))
            fc.append(f"[{li}:v]scale={lw}:-1,format=rgba,fade=t=in:st=0:d=0.45:alpha=1,setpts=PTS+{st:.3f}/TB[logo]")
        if end.get("cta"):
            ctaf = (end["work"] / "endcard.txt"); ctaf.write_text(wrap(end["cta"], w, h, "pop"), encoding="utf-8")
        namef = (end["work"] / "endname.txt"); namef.write_text(end.get("name", "CENA"), encoding="utf-8")
    vlabel = vcur
    fc.append(f"{vlabel}{post}[vpost]")
    vfinal = "[vpost]"
    if end:
        if end.get("logo"):
            fc.append(f"[vpost][logo]overlay=x=(W-w)/2:y=H*0.36-h/2:eof_action=pass[vlogo]"); vfinal = "[vlogo]"
        else:
            fc.append(f"{vfinal}" + kinetic_text(namef, "pop", w, h, E, end.get("color", color), start=st, size=max(22, w // 9),
                                                 ypos="h*0.36-th/2", font_style="Black").lstrip(",") + "[vname]")
            vfinal = "[vname]"
        if end.get("cta"):
            fc.append(f"{vfinal}" + kinetic_text(ctaf, "rise", w, h, E, end.get("color", color), start=st + 0.25,
                                                 size=max(16, w // 18), ypos="h*0.60-th/2").lstrip(",") + "[vcta]")
            vfinal = "[vcta]"
    enc = ["-c:v", "libx264", "-preset", "ultrafast" if preview else "veryfast", "-crf", "26" if preview else "20",
           "-pix_fmt", "yuv420p", "-threads", threads, "-c:a", "aac", "-ar", "48000", "-ac", "2"]
    graph = work / "assembly.txt"; graph.write_text(";".join(fc), encoding="utf-8")
    run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-filter_complex_threads", threads,
         *inputs, *extra_inputs, "-filter_complex_script", str(graph), "-map", vfinal, "-map", acur,
         "-t", f"{total:.3f}", *enc, str(joined)], 3600)
    change(p, progress=85)
    return joined, total
