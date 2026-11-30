"""Gera o LUT de cor do filme CENA (entrada: Rec709 já convertido do HLG)."""
import numpy as np, sys, colorsys
N = 33
out = sys.argv[1]
g = np.linspace(0, 1, N)
b, gg, r = np.meshgrid(g, g, g, indexing="ij")  # cube order: r fastest
rgb = np.stack([r, gg, b], -1).reshape(-1, 3)

def smooth(x, a, b_):
    t = np.clip((x - a) / (b_ - a), 0, 1); return t * t * (3 - 2 * t)

# 1) curva filmica: toe com preto levemente levantado, ombro suave
x = rgb
lum = x @ np.array([0.2126, 0.7152, 0.0722])
# contraste em S ao redor de 0.42
def scurve(v):
    v = np.clip(v, 0, 1)
    k = 1.7
    s = 0.42
    lo = s * (v / s) ** k
    hi = 1 - (1 - s) * ((1 - v) / (1 - s)) ** 1.15
    return np.where(v < s, lo, hi)
x = scurve(x)
x = 0.022 + x * (0.955 - 0.022)  # preto profundo mas nao esmagado; branco abaixo de 1 (rolloff)

# 2) hue/sat em HSV: magenta -> carmim, saturacao geral menor, vermelho preservado
h = np.zeros(len(x)); s = np.zeros(len(x)); v = np.zeros(len(x))
mx = x.max(1); mn = x.min(1); d = mx - mn + 1e-9
v = mx; s = np.where(mx > 0, d / (mx + 1e-9), 0)
rc, gc, bc = x[:, 0], x[:, 1], x[:, 2]
h = np.where(mx == rc, ((gc - bc) / d) % 6, np.where(mx == gc, (bc - rc) / d + 2, (rc - gc) / d + 4)) / 6.0
hd = h * 360
# empurra 280-345 (magenta/rosa) em direcao a 350 (carmim)
w_mag = smooth(hd, 270, 300) * (1 - smooth(hd, 340, 355))
hd = hd + w_mag * 0.8 * ((350 - hd))
# azul -> ciano leve
w_blue = smooth(hd, 200, 220) * (1 - smooth(hd, 250, 270))
hd = hd - w_blue * 12
h2 = (hd % 360) / 360
w_red = 1 - smooth(np.minimum(np.abs(((hd + 180) % 360) - 180 - 0), 360), 18, 40)  # perto de 0/360
w_red = np.maximum(w_red, 1 - smooth(np.abs(hd - 355), 10, 25))
sat_gain = 0.66 + 0.42 * w_red - 0.22 * w_mag
s2 = np.clip(s * sat_gain, 0, 1)
# limita saturacao nas altas luzes (luz de LED nao estoura chapado)
s2 = s2 * (1 - 0.35 * smooth(v, 0.8, 1.0))
i = np.floor(h2 * 6).astype(int) % 6; f = h2 * 6 - np.floor(h2 * 6)
p = v * (1 - s2); q = v * (1 - f * s2); t_ = v * (1 - (1 - f) * s2)
out_rgb = np.select([i[:, None] == k for k in range(6)], [
    np.stack([v, t_, p], 1), np.stack([q, v, p], 1), np.stack([p, v, t_], 1),
    np.stack([p, q, v], 1), np.stack([t_, p, v], 1), np.stack([v, p, q], 1)])
x = out_rgb

# 3) split tone: sombras frias (azul petroleo), altas neutras-quentes
l2 = x @ np.array([0.2126, 0.7152, 0.0722])
sh = (1 - smooth(l2, 0.0, 0.45))[:, None]
hi = smooth(l2, 0.55, 1.0)[:, None]
x = x + sh * np.array([-0.018, 0.004, 0.022]) + hi * np.array([0.018, 0.006, -0.014])
x = np.clip(x, 0, 1)

with open(out, "w") as fh:
    fh.write('TITLE "CENA filme"\nLUT_3D_SIZE %d\n' % N)
    for row in x:
        fh.write("%.6f %.6f %.6f\n" % tuple(row))
print("ok", out)
