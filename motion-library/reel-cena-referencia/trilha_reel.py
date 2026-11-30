"""Trilha original do filme CENA: hibrida de trailer, 120 BPM, Ré menor. Saída wav 48k estéreo."""
import numpy as np, wave, sys
SR = 48000
DUR = 37.0
N = int(SR * DUR)
rng = np.random.default_rng(11)
BEAT = 0.5
L = np.zeros(N); R = np.zeros(N)

def t_(d): return np.arange(int(d * SR)) / SR
def hz(m): return 440.0 * 2 ** ((m - 69) / 12)
def fir_lp(fc, taps=255):
    n = np.arange(taps) - (taps - 1) / 2
    h = np.sinc(2 * fc / SR * n) * np.blackman(taps); return h / h.sum()
def fir_hp(fc, taps=255):
    h = -fir_lp(fc, taps); h[(taps - 1) // 2] += 1; return h
def filt(x, h): return np.convolve(x, h, mode="same")
def put(sig, at, gain=1.0, pan=0.0):
    i = int(at * SR)
    if i >= N: return
    s = sig[: N - i] * gain
    gl = np.cos((pan + 1) * np.pi / 4); gr = np.sin((pan + 1) * np.pi / 4)
    L[i:i + len(s)] += s * gl * 1.414 / 1.414; R[i:i + len(s)] += s * gr
def saw(f, d, detune=0.0, maxh=9000):
    t = t_(d); out = np.zeros_like(t)
    f = f * (1 + detune)
    nh = int(maxh / f)
    ph0 = rng.uniform(0, 2 * np.pi)
    for k in range(1, nh + 1):
        out += np.sin(2 * np.pi * k * f * t + ph0 * k) / k
    return out * 0.55
def env_adsr(d, a, dec, s, r):
    t = t_(d); e = np.ones_like(t) * s
    e = np.where(t < a, t / max(a, 1e-4), e)
    m = (t >= a) & (t < a + dec); e[m] = 1 - (1 - s) * (t[m] - a) / dec
    m = t > d - r; e[m] *= np.clip((d - t[m]) / r, 0, 1)
    return e

# ---------- instrumentos ----------
def kick(g=1.0):
    t = t_(0.55); f = 42 + 120 * np.exp(-t * 32)
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) * np.exp(-t * 5.5)
    cl = filt(rng.standard_normal(len(t)), fir_hp(2500, 63)) * np.exp(-t * 400) * 0.5
    return np.tanh((s + cl) * 1.6) * 0.9 * g
def snare(g=1.0):
    t = t_(0.45); n = filt(rng.standard_normal(len(t)), fir_lp(9000, 63)); n = filt(n, fir_hp(900, 63))
    s = n * np.exp(-t * 16) * 0.75 + np.sin(2 * np.pi * 188 * t) * np.exp(-t * 28) * 0.6
    return np.tanh(s * 1.4) * g
def hat(g=1.0, open_=False):
    t = t_(0.25 if open_ else 0.08); n = filt(rng.standard_normal(len(t)), fir_hp(7500, 63))
    return n * np.exp(-t * (14 if open_ else 70)) * 0.35 * g
def tom(m=45, g=1.0):
    t = t_(0.7); f = hz(m) * (1 + 0.6 * np.exp(-t * 18))
    ph = 2 * np.pi * np.cumsum(f) / SR
    s = np.sin(ph) * np.exp(-t * 6) + filt(rng.standard_normal(len(t)), fir_lp(1500, 63)) * np.exp(-t * 30) * 0.3
    return np.tanh(s * 1.3) * g
def clap(g=1.0):
    t = t_(0.35); n = filt(filt(rng.standard_normal(len(t)), fir_hp(1000, 63)), fir_lp(4000, 63))
    e = np.zeros_like(t)
    for o in (0, 0.011, 0.022): e += (t >= o) * np.exp(-np.clip(t - o, 0, None) * (90 if o < 0.02 else 14))
    return n * e * 0.5 * g
def tick(g=1.0):
    t = t_(0.06); s = np.sin(2 * np.pi * 2400 * t) * np.exp(-t * 160) + filt(rng.standard_normal(len(t)), fir_hp(5000, 31)) * np.exp(-t * 300) * 0.4
    return s * 0.35 * g
def sub_boom(d=2.2, g=1.0, f0=55, f1=30):
    t = t_(d); f = f1 + (f0 - f1) * np.exp(-t * 3)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 1.6) * g
def impact(g=1.0):
    t = t_(2.6)
    n = filt(rng.standard_normal(len(t)), fir_lp(2500, 127)) * np.exp(-t * 9) * 0.6
    body = sub_boom(2.6, 1.0, 70, 32)
    crack = filt(rng.standard_normal(len(t)), fir_hp(3000, 63)) * np.exp(-t * 40) * 0.25
    return np.tanh((n + body + crack) * 1.5) * 0.8 * g
def bank(sig, cuts):
    return [filt(sig, fir_lp(c, 255)) for c in cuts]
def sweep(sig, cuts, curve):
    """curve: array (len sig) de 0..len(cuts)-1 (posição no banco de filtros)"""
    b = bank(sig, cuts); out = np.zeros_like(sig)
    for i in range(len(cuts)):
        w = np.clip(1 - np.abs(curve - i), 0, 1); out += b[i] * w
    return out
def braam(d=2.6, g=1.0, root=38):
    sig = np.zeros(int(d * SR))
    for m, a in ((root - 12, 1.0), (root, 0.8), (root + 7, 0.55), (root + 12, 0.35)):
        for dt in (-0.004, 0.0, 0.005):
            sig += saw(hz(m), d, dt, 5000) * a
    sig = np.tanh(sig * 0.9)
    t = t_(d); cuts = [180, 350, 700, 1400, 2600]
    curve = np.interp(t, [0, 0.12, 0.6, d], [1.5, 4, 2.2, 0.3])
    out = sweep(sig, cuts, curve) * env_adsr(d, 0.03, 0.5, 0.7, 1.4)
    return out * 0.32 * g
def riser(d=2.0, g=1.0):
    t = t_(d); n = rng.standard_normal(len(t))
    cuts = [300, 700, 1500, 3200, 6500, 11000]
    curve = np.interp(t, [0, d], [0, 5]) ** 1.0
    s = sweep(n, cuts, curve) * (t / d) ** 2.2 * 0.5
    f = 180 * (2 ** (t / d * 2.6))
    s += np.sin(2 * np.pi * np.cumsum(f) / SR) * (t / d) ** 2 * 0.25
    return s * g
def reverse_swell(d=1.0, g=1.0):
    r = impact(1.0)[: int(d * SR)][::-1]
    return r * np.linspace(0, 1, len(r)) ** 2 * g
def shimmer(d=3.0, g=1.0, notes=(74, 81, 86, 89)):
    t = t_(d); s = np.zeros_like(t)
    for i, m in enumerate(notes):
        s += np.sin(2 * np.pi * hz(m) * t + i) * (0.6 + 0.4 * np.sin(2 * np.pi * (3 + i) * t))
    return s * np.exp(-t * 1.2) * np.clip(t / 0.02, 0, 1) * 0.08 * g

# ---------- reverb ----------
def reverb(x, d=2.4, mix=0.25, lp=5000):
    t = t_(d); ir = rng.standard_normal(len(t)) * np.exp(-t * 3.2); ir = filt(ir, fir_lp(lp, 127)); ir /= np.sqrt((ir ** 2).sum())
    n = len(x) + len(ir); nf = 1 << (n - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, nf) * np.fft.rfft(ir, nf), nf)[: len(x)]
    return x * (1 - mix) + y * mix * 1.2

# ---------- arranjo do REEL (37 s): gancho 0-2 | intro 2-8 | build 8-16 | contagem 16-18 | drop 18-32 | logo 32-37 ----------
B = lambda k: k * BEAT
def chord_at(tt):
    if tt < 22: return (38, 41, 45)        # Dm
    if tt < 26: return (34, 38, 41)        # Bb
    if tt < 28: return (41, 45, 48)        # F
    if tt < 30: return (36, 40, 43)        # C
    return (38, 41, 45)
drums = np.zeros(N); music = np.zeros(N)
def add(buf, sig, at, g=1.0):
    i = int(round(at * SR))
    if i >= N or i < 0: return
    s = sig[: N - i] * g; buf[i:i + len(s)] += s
# GANCHO 0-2: painel aceso (impacto + braam curto) e rebobinada
add(music, impact(1.0), 0.0)
add(music, braam(1.5, 0.9), 0.0)
add(drums, kick(0.9), 0.0); add(drums, kick(0.7), 0.5); add(drums, snare(0.7), 1.0)
add(music, reverse_swell(0.6, 0.7), 1.4)
# INTRO 2-8: drone + tick + sub
dr_t = t_(6.3); drone = np.zeros(len(dr_t))
for m, a in ((26, 1), (38, .7), (45, .45), (50, .3), (53, .25)):
    for dt in (-0.003, 0.003): drone += saw(hz(m), 6.3, dt, 3000) * a
drone = sweep(drone, [150, 300, 600, 1100], np.interp(dr_t, [0, 6.3], [0, 3])) * np.clip(dr_t / 0.8, 0, 1) * 0.10
add(music, drone, 2.0)
for k in range(4, 16): add(drums, tick(0.9 if k % 2 == 0 else 0.55), B(k))
for at in (2.0, 4.0, 6.0): add(music, sub_boom(1.8, 0.4), at)
add(music, riser(1.0, 0.4), 7.0)
# BUILD 8-16
for k in range(16, 32):
    tt = B(k)
    add(drums, kick(0.75), tt); add(drums, hat(0.65), tt + 0.25)
    if tt >= 12: add(drums, hat(0.45), tt + 0.125); add(drums, hat(0.45), tt + 0.375)
    if tt >= 10 and k % 2 == 1: add(drums, clap(0.8), tt)
for at in (11.5, 11.625, 11.75, 11.875, 13.5, 13.625, 13.75, 13.875):
    add(drums, tom(45 if at % 0.25 == 0 else 40, 0.7), at)
for i in range(int(8 / 0.25)):
    tt = 8 + i * 0.25
    s = saw(hz(26), 0.22, 0, 1200) + np.sin(2 * np.pi * hz(26) * t_(0.22)) * 0.8
    s *= env_adsr(0.22, 0.004, 0.08, 0.5, 0.06)
    add(music, filt(s, fir_lp(600 + (tt - 8) * 90, 127)) * 0.32, tt)
for i in range(int(14 / 0.25)):
    tt = 18 + i * 0.25
    root = chord_at(tt)[0] - 12
    s_ = saw(hz(root), 0.22, 0, 1500) + np.sin(2 * np.pi * hz(root) * t_(0.22)) * 0.9
    s_ *= env_adsr(0.22, 0.004, 0.08, 0.55, 0.06)
    add(music, filt(s_, fir_lp(1100, 127)) * 0.42, tt)
def arp_note(m, d=0.12):
    return filt(saw(hz(m), d, 0, 7000) * env_adsr(d, 0.002, 0.06, 0.25, 0.04), fir_lp(2800, 127))
arp = np.zeros(N); pat = [0, 12, 7, 12, 3, 12, 7, 15]
def do_arp(a, b, g):
    i = 0; tt = a
    while tt < b - 1e-6:
        ch = chord_at(tt); base = ch[0] + 24; iv = pat[i % 8]
        add(arp, arp_note(base + (iv if iv != 3 else ch[1] - ch[0])), tt, g); i += 1; tt += 0.125
do_arp(12, 16, 0.11); do_arp(18, 32, 0.14)
d_ = int(0.375 * SR); echo = np.zeros(N); echo[d_:] = arp[:-d_] * 0.35; echo[2*d_:] += arp[:-2*d_] * 0.15
arpL = arp + echo * 0.7; arpR = arp * 0.85 + np.roll(echo, int(0.01 * SR))
# CONTAGEM 16-18: três tons nos tempos 16.5/17/17.5 + riser e rufar
for at, m in ((16.5, 45), (17.0, 43), (17.5, 40)): add(drums, tom(m, 0.9), at); add(music, sub_boom(0.5, 0.35), at)
add(music, riser(1.9, 0.8), 16.0)
tt = 16.6; step = 0.125
while tt < 17.8:
    add(drums, snare(0.25 + 0.5 * (tt - 16.6) / 1.2), tt); step = max(0.04, step * 0.88); tt += step
add(music, reverse_swell(0.6, 0.9), 17.4)
# DROP 18-32
add(music, impact(1.2), 18.0); add(music, braam(2.8, 1.5), 18.0)
add(music, braam(2.4, 0.8, 34), 22.0); add(music, braam(2.0, 0.7, 41), 26.0)
add(music, braam(1.8, 0.7, 36), 28.0); add(music, braam(2.2, 0.8), 30.0)
for k in range(36, 64):
    tt = B(k)
    add(drums, kick(1.0), tt)
    if k % 4 == 0: add(music, sub_boom(1.0, 0.45), tt)
    if k % 2 == 1: add(drums, snare(1.0), tt); add(drums, clap(0.6), tt)
    if k % 4 == 3: add(drums, kick(0.75), tt + 0.25)
    add(drums, hat(0.6), tt); add(drums, hat(0.4), tt + 0.25); add(drums, hat(0.35), tt + 0.125); add(drums, hat(0.35), tt + 0.375)
    if k % 8 == 7: add(drums, tom(43, 0.6), tt); add(drums, tom(38, 0.6), tt + 0.25)
for a, b in ((18, 22), (22, 26), (26, 28), (28, 30), (30, 32)):
    ch = chord_at(a + 0.1); d = b - a; pad = np.zeros(int(d * SR))
    for m in ch:
        for dt in (-0.005, 0.005): pad += saw(hz(m + 12), d, dt, 4000)
    add(music, filt(pad, fir_lp(2200, 255)) * env_adsr(d, 0.15, 0.3, 0.8, 0.3) * 0.08, a)
add(music, riser(0.9, 0.5), 31.1)
# LOGO 32-37
add(music, impact(1.15), 32.0); add(music, braam(3.6, 0.8), 32.0)
add(music, shimmer(4.5, 1.1), 32.0); add(music, sub_boom(3.5, 0.55, 58, 30), 32.0)
tail_t = t_(4.5); tail = np.zeros(len(tail_t))
for m, a in ((26, 1), (38, .6), (45, .4)): tail += saw(hz(m), 4.5, 0.002, 1500) * a
add(music, filt(tail, fir_lp(500, 255)) * np.exp(-tail_t * 0.7) * 0.08, 32.0)

# ---------- mix ----------
drums_r = reverb(drums, 1.4, 0.14, 7000)
music_r = reverb(music, 2.6, 0.22, 5000)
L = music_r + drums_r + reverb(arpL, 2.0, 0.3, 6000)
R = music_r + drums_r + reverb(arpR, 2.0, 0.3, 6000)
# largura: pequeno atraso no lado direito da musica
dly = int(0.012 * SR); R[dly:] = R[dly:] - music_r[dly:] * 0.25 + music_r[:-dly] * 0.25
# fade final
ft = np.clip((DUR - np.arange(N) / SR) / 1.4, 0, 1); L *= ft; R *= ft
x = np.stack([L, R], 1)
x = np.tanh(x / np.abs(x).max() * 1.15) * 0.89
pcm = (x * 32767).astype(np.int16)
with wave.open(sys.argv[1], "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
print("ok")
