"""Cortes do Reel com grade individual por take. uso: python fazer_clips.py [nomes...]"""
import subprocess, sys
from concurrent.futures import ThreadPoolExecutor
P = "/Users/apple/EDIT-IA-PRO/bastidores-camara-2/reel-cena/"
sys.path.insert(0, P + "ferramentas")
from grade import cadeia
V = "/Users/apple/EDIT-IA-PRO/bastidores-camara-2/"
dia = dict(exp=-0.07, gamma=0.74, temp=5600, sat=0.92, halo=0.22, vinheta=0.5)       # galpão de dia: frio neutro, sem esmagar
led = dict(exp=-0.05, gamma=0.80, sat=0.88, halo=0.38, vinheta=0.55)                 # LED rosa: segura magenta, halation no painel
azul = dict(exp=-0.06, gamma=0.78, sat=0.96, halo=0.42, vinheta=0.55, temp=7000)      # salão iluminado: azul/rosa, profundidade
op = dict(exp=-0.03, gamma=0.82, sat=0.9, halo=0.30, vinheta=0.6)                    # operador: pele preservada
jobs = [
 ("h9492", "IMG_9492.MOV", 0.0, 5.5, led, 1),
 ("a9487", "IMG_9487.MOV", 0.0, 4.0, dia, 1),
 ("b9487", "IMG_9487.MOV", 12.0, 8.0, dia, 1),
 ("a9488", "IMG_9488.MOV", 0.0, 8.0, dia, 1),
 ("b9488", "IMG_9488.MOV", 19.0, 7.0, dia, 1),
 ("a9490", "IMG_9490.MOV", 7.5, 4.5, led, 1),
 ("b9490", "IMG_9490.MOV", 13.5, 4.0, dict(led, sat=0.82), 1),
 ("a9491", "IMG_9491.MOV", 3.0, 6.0, op, 1),
 ("b9491", "IMG_9491.MOV", 15.0, 3.5, led, 1),
 ("c9491", "IMG_9491.MOV", 22.0, 14.7, op, 1),
 ("s9493", "IMG_9493.MOV", 6.0, 3.0, dict(led, gamma=0.76), 4),
 ("a9495", "IMG_9495.MOV", 0.0, 10.0, led, 1),
 ("b9495", "IMG_9495.MOV", 14.0, 15.0, op, 1),
 ("c9498", "IMG_9498.MOV", 16.0, 8.0, led, 1),
 ("w9499", "IMG_9499.MOV", 0.0, 3.25, azul, 1),
 ("w9502", "IMG_9502.MOV", 0.0, 12.0, azul, 1),
 ("a9504", "IMG_9504.MOV", 0.0, 14.5, led, 1),
]
only = sys.argv[1:]
def run(j):
    nome, f, ss, dur, kw, slow = j
    if only and nome not in only: return
    vf = cadeia(**kw)
    vf = (f"setpts={slow}*(PTS-STARTPTS),fps=30," if slow > 1 else "fps=30,") + vf + ",scale=1080:1920:flags=lanczos,setsar=1"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(ss), "-t", str(dur), "-i", V + f, "-an", "-vf", vf,
           "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-g", "15", "-bf", "0", "-pix_fmt", "yuv420p",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
           "-movflags", "+faststart", P + "assets/clips/" + nome + ".mp4"], check=True)
    if slow == 1:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(ss), "-t", str(dur), "-i", V + f, "-vn", "-ac", "2", "-ar", "48000", P + "assets/somreal/" + nome + ".wav"])
    print("ok", nome, flush=True)
with ThreadPoolExecutor(4) as ex:
    list(ex.map(run, jobs))
print("fim")
