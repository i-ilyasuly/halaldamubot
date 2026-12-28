"""Ойлану белгісінің кадр парақтарын салады: assets/thinking/{ring,walk}-{dark,light}.png (фоны мөлдір).
curves.json: әр нүктенің әр кадрдағы жарықтығы (видеодан өлшенген, 160 px тор, 60 кадр/с), 0 = сөніп тұр.
Керегі: python3, numpy, scipy, pillow.   python3 tools/thinking/make.py [кадр өлшемі, px]"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(HERE, 'curves.json')))
SIZE = int(sys.argv[1]) if len(sys.argv) > 1 else 64   # 16 dp × 4
SS = 4                                                 # артық дәлдікпен салып, кішірейтеміз
N = SIZE * SS
S = N / 160.0                                          # видео пикселінен сурет пикселіне
PITCH = N / 7.0
yy, xx = np.mgrid[0:N, 0:N] + 0.5
CI, RI = np.minimum((xx / PITCH).astype(int), 6), np.minimum((yy / PITCH).astype(int), 6)
# Патша 2026-12-24: белгі шаршы емес, дөңгелек. 7×7 тордың бұрыштары алынады (37 нүкте қалады), нүктелердің өзі де дөңгелек.
DISC = np.array([[(r - 3) ** 2 + (c - 3) ** 2 <= 10 for c in range(7)] for r in range(7)])
ROUND = 1.1                                            # дөңгелек нүкте шаршыдан кіші көрінбеуі үшін
DX, DY = np.abs(xx - (CI + 0.5) * PITCH), np.abs(yy - (RI + 0.5) * PITCH)

# Түсі орнына қарай (Патша 2026-12-28): ортасы көк, айналасы жасыл, шеті сары. Сақина жайылғанда үш түстен өтеді.
ZONE = np.array([[0 if (r - 3) ** 2 + (c - 3) ** 2 <= 2 else 1 if (r - 3) ** 2 + (c - 3) ** 2 <= 8 else 2 for c in range(7)] for r in range(7)])
rgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]

def dots(half):
    h = np.where(DISC, half, 0)[RI, CI] * S * ROUND
    return np.clip(0.5 + h - np.hypot(DX, DY), 0, 1) * (h > 0)

K = {}

def over(top, alpha, under):
    """RGBA (алдын ала көбейтілген) қабаттарын беттестіру."""
    a = alpha[..., None]
    return np.concatenate([np.broadcast_to(np.asarray(top, float), alpha.shape + (3,)) * a, 255 * a], -1) + under * (1 - a)

def draw(level):
    on = level > 0
    hue, page = np.array([rgb(h) for h in K['hues']], float)[ZONE], np.array(K['page'], float)
    tint, flare = (np.interp(level, K['levels'], K[k])[..., None] if k in K else 0 for k in ('tint', 'flare'))
    color = (page * (1 - tint) + hue * tint) * (1 - flare) + 255 * flare
    lit = dots(np.where(on, np.interp(level, K['sizeLevels'], K['halfSize']), 0))
    strength = np.interp(level, K['sizeLevels'], K['glow']) * on * K.get('glowScale', 1)
    glow = gaussian_filter(lit * strength[RI, CI], K['glowSigma'] * S).clip(0, 1)
    im = over((page * (1 - K['restTint']) + hue * K['restTint'])[RI, CI], dots(np.full((7, 7), K['restHalf'])), np.zeros((N, N, 4)))
    im = over(hue[RI, CI], glow, im)
    im = over(color[RI, CI], lit, im)
    return im.reshape(SIZE, SS, SIZE, SS, 4).mean((1, 3))

def palette(im, n=256, rounds=12):
    """RGBA суретті 256 түске қысқартады (k-means): файл 4 есе кіші, айырмасы орташа 255-тен 1–2."""
    colors, back, count = np.unique(im.reshape(-1, 4), axis=0, return_inverse=True, return_counts=True)
    w = colors.astype(float); w[:, :3] *= w[:, 3:] / 255   # мөлдір пиксельдің түсі маңызды емес
    pick = np.argsort(w @ [0.3, 0.6, 0.1, 0.5])[np.linspace(0, len(w) - 1, n).astype(int)]
    c = w[pick]; weight = np.sqrt(count)
    for _ in range(rounds):
        near = ((w ** 2).sum(1)[:, None] - 2 * w @ c.T + (c ** 2).sum(1)).argmin(1)
        for ch in range(4):
            c[:, ch] = np.bincount(near, w[:, ch] * weight, n) / np.maximum(np.bincount(near, weight, n), 1e-9)
    near = ((w ** 2).sum(1)[:, None] - 2 * w @ c.T + (c ** 2).sum(1)).argmin(1)
    near[w[:, 3] == 0] = 0; c[0] = 0                       # толық мөлдір орын толық мөлдір қалады
    rgb = np.where(c[:, 3:] > 0, c[:, :3] * 255 / np.maximum(c[:, 3:], 1e-9), 0).round().clip(0, 255).astype(np.uint8)
    out = Image.fromarray(near[back.reshape(-1)].reshape(im.shape[:2]).astype(np.uint8), 'P')
    out.putpalette(rgb.tobytes())
    return out, bytes(c[:, 3].round().clip(0, 255).astype(np.uint8))

def sheet(levels, cols, name):
    rows = -(-len(levels) // cols)
    out = np.zeros((rows * SIZE, cols * SIZE, 4))
    for i, lv in enumerate(levels):
        y, x = divmod(i, cols)
        out[y * SIZE:(y + 1) * SIZE, x * SIZE:(x + 1) * SIZE] = draw(lv)
    out[..., :3] = np.where(out[..., 3:] > 0.5, out[..., :3] * 255 / np.maximum(out[..., 3:], 0.5), 0)
    im, alpha = palette(out.round().clip(0, 255).astype(np.uint8))
    path = os.path.join(HERE, '..', '..', 'assets', 'thinking', name)
    im.save(path, optimize=True, transparency=alpha)
    d = np.asarray(Image.open(path).convert('RGBA')).astype(float)
    err = max((((d[..., :3] - bg) * d[..., 3:] - (out[..., :3] - bg) * out[..., 3:]) ** 2).mean() ** 0.5 / 255 for bg in (0, 255))
    print(name, out.shape[1], 'x', out.shape[0], os.path.getsize(path) // 1024, 'KB, орташа айырма', round(float(err), 1))

dist = lambda r, c: str((r - 3) ** 2 + (c - 3) ** 2)
ring = np.array([[[D['ring'][dist(r, c)][t] for c in range(7)] for r in range(7)] for t in range(80)])
walk = np.array(D['walk']).transpose(2, 0, 1)
for theme in ('dark', 'light'):
    K = D[theme]
    sheet(ring, 10, f'ring-{theme}.png')
    sheet(walk, 16, f'walk-{theme}.png')
