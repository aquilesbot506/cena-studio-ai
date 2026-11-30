#!/usr/bin/env python3
"""Creative engine / direction / music tests (offline, synthetic media).

Covers the v0.6.1 audit items: timeline resolved in frames (manifest == real output), block assembly
(no FFmpeg pass with more than BLOCK+1 inputs), slow motion by frame rate without breaking the source range,
camera-movement detection (moving shots get no digital move), direction grammar (mostly motivated cuts,
no experimental transitions in premium modes), music confidence and loop-aware beats, real-width text.

Usage: python3 tests/engine_test.py   (exit 0 = all passed)
"""
import json
import math
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
import creative_engine as engine  # noqa: E402
import direction  # noqa: E402
import fontmetrics  # noqa: E402
import music  # noqa: E402

FAILED = []
WORK = Path(tempfile.mkdtemp(prefix="cena-engine-"))


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" — {detail}"))
    if not cond: FAILED.append(name)


def sh(args):
    return subprocess.run(args, capture_output=True, check=True).stdout


CALLS = []


def run(args, timeout=1800):
    CALLS.append(args)
    return subprocess.run(args, capture_output=True, check=True, timeout=timeout).stdout


def clip(name, src, seconds, fps=30, audio=True):
    path = WORK / name
    args = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"{src}:d={seconds}:r={fps}"]
    if audio: args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}"]
    args += ["-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", "-shortest", str(path)]
    sh(args)
    return path


# ---------------------------------------------------------------- camera movement
static = clip("static.mp4", "testsrc2=size=640x360", 4)
# A pan: a wide test pattern scrolled horizontally (camera movement), and a flicker (light change, no movement).
moving = WORK / "moving.mp4"
sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=1920x360:d=4:r=30", "-vf",
    "crop=640:360:x='min(1280,t*240)':y=0", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", str(moving)])
flicker = WORK / "flicker.mp4"
sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:d=4:r=30", "-vf",
    "eq=brightness='0.25*sin(t*12)':eval=frame", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", str(flicker)])
s_static = direction.shot_stats(run, static, 0.5, 2)
s_moving = direction.shot_stats(run, moving, 0.5, 2)
s_flicker = direction.shot_stats(run, flicker, 0.5, 2)
check("plano parado detectado como parado", s_static and s_static["camera"] == "static", s_static)
check("panorâmica detectada como movimento de câmera", s_moving and s_moving["camera"] == "moving", s_moving)
check("variação de luz (LED) não é movimento de câmera", s_flicker and s_flicker["camera"] == "static", s_flicker)

# ---------------------------------------------------------------- exposure matching
dark = {"brilho": 50, "contraste": 30, "saturacao": 20, "camera": "static"}
mid = {"brilho": 120, "contraste": 30, "saturacao": 20, "camera": "static"}
g = direction.match_exposure([dark, mid, mid, None])
check("equalização de exposição clareia o plano escuro e mantém os demais", g[0] and g[0] > 1.05 and g[1] is None and g[3] is None, g)

# ---------------------------------------------------------------- text by real width
fpath = engine.font("SemiBold")
long = "Estrutura completa de palco, som, iluminação e painéis de LED para eventos corporativos e festivais"
lines, size = engine.text_layout(long, 540, 960, "rise")
widest = max(fontmetrics.text_width(fpath, ln, size) for ln in lines)
check("texto quebrado pela largura real, sem cortar palavras", len(lines) <= 3 and widest <= 540 * 0.8 + 1 and " ".join(lines) == " ".join(long.split()), (lines, widest, size))
cta, _ = engine.text_layout("Fale com a CENA Produções hoje mesmo", 320, 568, "rise", "Medium", base=16, max_lines=2)
check("quebra equilibrada (sem palavra órfã)", len(cta) == 1 or min(len(x) for x in cta) >= 0.5 * max(len(x) for x in cta), cta)

# ---------------------------------------------------------------- music
def click_track(path, bpm, seconds, noise=False):
    sr = 22050
    with wave.open(str(path), "wb") as wv:
        wv.setnchannels(1); wv.setsampwidth(2); wv.setframerate(sr)
        out = bytearray(); period = 60 / bpm; seed = 12345
        for i in range(sr * seconds):
            t = i / sr
            if noise:
                seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                v = ((seed / 0x7FFFFFFF) - 0.5) * 0.6
            else:
                ph = t % period
                v = 0.8 * math.exp(-ph * 30) * math.sin(2 * math.pi * 70 * t) + 0.03 * math.sin(2 * math.pi * 330 * t)
            out += struct.pack("<h", int(max(-1, min(1, v)) * 30000))
        wv.writeframes(bytes(out))
    return path


info = music.analyze(run, click_track(WORK / "clk.wav", 128, 12))
check("BPM de trilha regular", info and abs(info["bpm"] - 128) < 1.5, info and info["bpm"])
check("confiança alta em pulsação regular", info and info["confidence"] >= music.MIN_CONFIDENCE, info and info["confidence"])
noise = music.analyze(run, click_track(WORK / "noise.wav", 128, 12, noise=True))
check("confiança baixa em trilha sem pulsação", noise is None or noise["confidence"] < music.MIN_CONFIDENCE, noise and noise["confidence"])
beats, strong, energy = music.looped(info, 30)
check("batidas seguem o loop real da trilha (sem extrapolar)", beats and beats[-1] >= 29 and all(b2 > b1 for b1, b2 in zip(beats, beats[1:])) and
      any(abs(b - (info["beats"][0] + info["duration"])) < 1e-3 for b in beats), beats[:3])
media = [{"id": "a", "duration": 60.0, "fps": 30, "width": 1920, "height": 1080, "audio": True}]
cuts = [{"arquivo": "a", "inicio": float(i * 3), "duracao": 2.0} for i in range(12)]
snapped = music.snap_cuts(cuts, beats, {"a": media[0]}, 20.0, [4, 2, 8])
check("sincronização completa a duração pedida", abs(sum(c["duracao"] for c in snapped) - 20.0) < 0.05, sum(c["duracao"] for c in snapped))
soft = music.soft_snap(cuts[:6], beats, {"a": media[0]})
check("ajuste suave (Commercial) preserva a duração total", abs(sum(c["duracao"] for c in soft) - 12.0) < 1e-6)

# ---------------------------------------------------------------- direction grammar
media2 = [{"id": f"m{k}", "duration": 30.0, "fps": 30, "width": 1920, "height": 1080, "audio": True} for k in range(4)]
plan = {"cortes": [{"arquivo": f"m{i % 4}", "inicio": float(i), "duracao": 1.8} for i in range(24)]}
engine.treat(plan, "cinematic", media2, None, None, (1080, 1920))
trs = [c["transicao"] for c in plan["cortes"][:-1]]
roles = [c["papel"] for c in plan["cortes"]]
check("Cinematic: maioria de cortes secos motivados", trs.count("cut") / len(trs) >= 0.6, trs)
check("modos premium sem efeitos experimentais", not {"circleopen", "pixelize", "radial"} & set(trs), set(trs))
check("papéis narrativos: gancho, clímax, respiro e encerramento", roles[0] == "gancho" and roles[-1] == "encerramento" and "climax" in roles and roles[-2] == "respiro", roles)
check("transição para o respiro é dissolve", plan["cortes"][-3]["transicao"] == "dissolve", plan["cortes"][-3]["transicao"])
plan2 = {"cortes": [{"arquivo": "m0", "inicio": 1.0, "duracao": 2.0, "camera": "moving", "movimento": "push_in"},
                    {"arquivo": "m1", "inicio": 1.0, "duracao": 2.0}]}
engine.treat(plan2, "social", media2, None, None, (540, 960))
check("plano com movimento original não recebe movimento digital", plan2["cortes"][0]["movimento"] == "static")
lowres = [{"id": "m0", "duration": 30.0, "fps": 30, "width": 640, "height": 360, "audio": True}]
plan3 = {"cortes": [{"arquivo": "m0", "inicio": 1.0, "duracao": 2.0}, {"arquivo": "m0", "inicio": 5.0, "duracao": 2.0}]}
engine.treat(plan3, "social", lowres, None, None, (1080, 1920))
check("sem zoom digital quando a resolução de origem é insuficiente", all(c["movimento"] == "static" for c in plan3["cortes"]))
check("câmera lenta pela taxa de quadros", engine.slowmo_speed(60) == 0.5 and engine.slowmo_speed(48) == 0.625 and engine.slowmo_speed(30) == 1.0)

# ---------------------------------------------------------------- climax position
front = [1.0] * 6 + [0.2] * 24          # energy peak in the first seconds (trailer-like start of a track)
cs = music.climax_window(front, 30.0)
check("clímax nunca na primeira metade, mesmo com energia no início", cs is not None and cs >= 30.0 * 0.45, cs)
late = [0.2] * 20 + [1.0] * 6 + [0.2] * 4
check("clímax segue a energia quando ela já está no fim", music.climax_window(late, 30.0) in (20.0, 21.0, 22.0), music.climax_window(late, 30.0))
cuts_c = [{"arquivo": "x", "inicio": 0, "duracao": 2.7} for _ in range(11)]
roles_c = direction.assign_roles(cuts_c, front, music.climax_window(front, 29.7))
first_climax = roles_c.index("climax") if "climax" in roles_c else -1
check("curva: gancho, crescendo antes do clímax e clímax no último terço", first_climax >= 5 and "crescendo" in roles_c[:first_climax], roles_c)

# ---------------------------------------------------------------- UI guards (architect audit A01/A04)
tpl = (Path(__file__).resolve().parent.parent / "templates" / "project.html").read_text(encoding="utf-8")
check("recriação automática só envia consentimento explícito (=== true)", "consent_text_ai!==false" not in tpl and "consent_vision!==false" not in tpl
      and "consent_text_ai:r.consent_text_ai===true" in tpl and "consent_vision:r.consent_vision===true" in tpl)
check("troca de versão redesenha player e timeline", "current=k;renderStage();renderStrip()" in tpl)

# ---------------------------------------------------------------- Reviewer: exact frames (architect audit A03)
import auto  # noqa: E402
qcf = WORK / "qc30.mp4"
sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x568:r=30:d=2", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
    "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", "-shortest", str(qcf)])
ok60, f60 = auto.qc(qcf, 2.0, (320, 568), None, 60)
ok61, f61 = auto.qc(qcf, 2.0, (320, 568), None, 61)
check("Reviewer aprova quando os quadros batem com o manifesto", ok60, f60)
check("Reviewer reprova um único quadro de diferença", (not ok61) and any("quadros" in x for x in f61), f61)

# ---------------------------------------------------------------- soft snap respects the next clip (architect audit A05)
mshort = {"a": {"id": "a", "duration": 30.0, "fps": 30}, "b": {"id": "b", "duration": 2.0, "fps": 30}}
pair = [{"arquivo": "a", "inicio": 0.0, "duracao": 2.2}, {"arquivo": "b", "inicio": 0.0, "duracao": 2.0}, {"arquivo": "a", "inicio": 5.0, "duracao": 2.0}]
snapped = music.soft_snap(pair, [2.0, 4.0, 6.0], mshort)
check("soft snap não estende o próximo corte além do material dele", snapped[1]["duracao"] <= 2.0 and abs(sum(c["duracao"] for c in snapped) - 6.2) < 1e-6, snapped)
pair2 = [{"arquivo": "a", "inicio": 0.0, "duracao": 2.2}, {"arquivo": "a", "inicio": 10.0, "duracao": 2.0}, {"arquivo": "a", "inicio": 5.0, "duracao": 2.0}]
snapped2 = music.soft_snap(pair2, [2.0, 4.0, 6.0], mshort)
check("soft snap ainda alinha quando há material", abs(snapped2[0]["duracao"] - 2.0) < 1e-6 and abs(sum(c["duracao"] for c in snapped2) - 6.2) < 1e-6, snapped2)

# ---------------------------------------------------------------- SFX follow the rendered manifest (architect audit A02)
import sound  # noqa: E402
man_sfx = {"fps": 30, "frames": 180, "cortes": [
    {"start_frame": 0, "frames": 61, "transicao": "dissolve"},
    {"start_frame": 61, "frames": 59, "transicao": "cut"},        # the resolver dropped this transition
    {"start_frame": 120, "frames": 60, "transicao": "cut"}]}
fx_in = [{"kit": "k", "entry": "a.wav", "time": 1.8, "volume": 0.3, "cut": 0, "needs_transition": True},
         {"kit": "k", "entry": "b.wav", "time": 3.8, "volume": 0.3, "cut": 1, "needs_transition": True},
         {"kit": "k", "entry": "c.wav", "time": 5.5, "volume": 0.3}]
fx_out = sound.resolve_effects(fx_in, man_sfx)
check("SFX reposicionado pela fronteira real em quadros", fx_out[0]["time"] == round(61 / 30 - 0.2, 3), fx_out)
check("SFX de transição eliminada pelo resolve é removido", all(x["entry"] != "b.wav" for x in fx_out), fx_out)
check("SFX manual mantém o tempo escolhido", any(x["entry"] == "c.wav" and x["time"] == 5.5 for x in fx_out), fx_out)

mtail = {"a": {"id": "a", "duration": 30.0, "fps": 30}, "z": {"id": "z", "duration": 2.6, "fps": 30}}
tail = [{"arquivo": "a", "inicio": 0.0, "duracao": 7.49}, {"arquivo": "z", "inicio": 0.0, "duracao": 2.51}]
st2 = music.soft_snap(tail, [0.25 + 0.5 * k for k in range(30)], mtail, tolerance=0.26)
check("soft snap usa a outra batida quando a mais próxima não cabe no material", abs(st2[0]["duracao"] - 7.75) < 1e-6 and abs(st2[1]["duracao"] - 2.25) < 1e-6, st2)

# ---------------------------------------------------------------- editing guidelines (editor-video skill)
import guide  # noqa: E402
rules = guide.prompt_rules("cinematic")
check("diretrizes de edição no prompt do Director (compactas)", len(rules) < 2600 and "DIREÇÃO POR BLOCOS" in rules
      and "FIDELIDADE" in rules and "2 a 4 s" in rules, len(rules))
lut = Path(__file__).resolve().parent.parent / "static" / "luts" / "cena.cube"
lut_out = WORK / "lut.png"
sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x568:d=0.1", "-vf", f"lut3d=file={lut}", "-frames:v", "1", str(lut_out)])
check("LUT CENA Filme aplica no FFmpeg", lut_out.is_file() and lut_out.stat().st_size > 1000)
quiet = WORK / "quiet.mp4"
sh(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x568:r=30:d=6", "-f", "lavfi", "-i", "sine=frequency=330:duration=6",
    "-af", "volume=-30dB", "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast", "-shortest", str(quiet)])
import sound  # noqa: E402,F811
mastered = sound.master_loudness(quiet, WORK, run)
meas = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(mastered), "-af", "ebur128=peak=true", "-f", "null", "-"],
                      capture_output=True).stderr.decode(errors="replace")
import re as _re  # noqa: E402
ii = _re.findall(r"I:\s+(-?[\d.]+) LUFS", meas)
check("masterização final em -14 LUFS (portão da skill)", ii and abs(float(ii[-1]) + 14) <= 1.0, ii[-1:] if ii else meas[-200:])

# ---------------------------------------------------------------- resolve (frames)
m60 = [{"id": "s", "duration": 5.0, "fps": 60, "width": 1920, "height": 1080, "audio": True}]
man = engine.resolve([{"arquivo": "s", "inicio": 3.0, "duracao": 1.5, "velocidade": 0.5, "transicao": "dissolve", "dur_transicao": 0.6},
                      {"arquivo": "s", "inicio": 4.0, "duracao": 1.0}], m60)
c0 = man["cortes"][0]
check("câmera lenta sem material suficiente recua o início em vez de acelerar", c0["velocidade"] == 0.5 and c0["inicio"] + (c0["frames"] + c0["transicao_frames"]) / 30 * 0.5 <= 5.0 + 1e-6, c0)
seq = [{"arquivo": "s", "inicio": 0.0, "duracao": 0.333} for _ in range(30)]
man = engine.resolve(seq, [{"id": "s", "duration": 5.0, "fps": 30}])
check("timeline quantizada sem deriva acumulada", man["frames"] == round(0.333 * 30 * 30), man["frames"])

# ---------------------------------------------------------------- full render: blocks + manifest == output
LOOKS = {"Natural": "eq=contrast=1.02", "Cinematic Contrast": "eq=contrast=1.1"}
src = [clip(f"c{k}.mp4", f"testsrc2=size=1280x720", 6, fps=60 if k == 1 else 30, audio=k != 2) for k in range(3)]
proj = WORK / "proj"; (proj / "originals").mkdir(parents=True)
media3 = []
for k, pth in enumerate(src):
    dst = proj / "originals" / pth.name; dst.write_bytes(pth.read_bytes())
    media3.append({"id": pth.name, "duration": 6.0, "fps": 60 if k == 1 else 30, "width": 1280, "height": 720, "audio": k != 2})
plan = {"titulo": "Teste de montagem em blocos", "cortes": [{"arquivo": media3[i % 3]["id"], "inicio": round(0.3 * (i % 5), 2), "duracao": 0.9} for i in range(14)]}
engine.treat(plan, "social", media3, None, None, (320, 568))
work = proj / "work"; work.mkdir()
(work / "title.txt").write_text("Teste de montagem em blocos", encoding="utf-8")
CALLS.clear()
ctx = {"run": run, "change": lambda *a, **k: None, "looks": LOOKS}
project = {"look": "Natural", "sound_text": {"text_enabled": True, "color": "#e53945"},
           "end_card": {"name": "CENA", "cta": "Fale com a CENA Produções hoje mesmo", "color": "#e53945", "work": work}}
plan["cortes"][3]["texto"] = "Valorização técnica do painel de LED"
joined, total = engine.render(ctx, proj, project, plan, media3, work, 320, 568, "preview", "1", work / "title.txt")
info = json.loads(sh(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames",
                      "-show_entries", "format=duration", "-of", "json", str(joined)]))
frames = int(info["streams"][0]["nb_read_frames"])
check("vídeo final tem exatamente os quadros do manifesto", frames == plan["manifest"]["frames"], (frames, plan["manifest"]["frames"]))
check("manifesto gravado no trabalho", (work / "render_manifest.json").is_file())
inputs = [sum(1 for a in c if a == "-i") for c in CALLS if c[0] == "ffmpeg" and "-filter_complex_script" in c]
check("montagem em blocos: nenhuma passada com mais de BLOCK entradas (+ logo)", inputs and max(inputs) <= engine.BLOCK + 1 and len(inputs) >= 2, inputs)
dec = [c for c in CALLS if c[0] == "ffmpeg" and "-filter_complex_script" in c]
check("decodificadores de entrada limitados a 1 thread", all(c[c.index("-i") - 2:c.index("-i")] == ["-threads", "1"] for c in dec))
seg_calls = [c for c in CALLS if c[0] == "ffmpeg" and any(str(x).startswith(str(work / "seg-")) for x in c)]
slow = [c for c in seg_calls if any("setpts=" in str(x) and "*PTS" in str(x) and "STARTPTS" not in str(x) for x in c)]
check("áudio ambiente não é desacelerado na câmera lenta", all(not any("atempo" in str(x) for x in c) for c in seg_calls))
print(f"(segmentos em câmera lenta: {len(slow)})")

print()
print("OK" if not FAILED else "FALHAS: " + ", ".join(FAILED))
sys.exit(1 if FAILED else 0)
