"""Ойлану белгісінің кадр парақтарын салады: assets/thinking/ring.png, walk.png.
curves.json: әр нүктенің әр кадрдағы жарықтығы (видеодан өлшенген, 160 px тор, 60 кадр/с), 0 = сөніп тұр.
Керегі: python3, numpy, scipy, pillow.   python3 tools/thinking/make.py [кадр өлшемі, px]"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(HERE, 'curves.json')))
K = D['look']
SIZE = int(sys.argv[1]) if len(sys.argv) > 1 else 90   # 22.5 dp × 4
SS = 4                                                 # артық дәлдікпен салып, кішірейтеміз
N = SIZE * SS
S = N / 160.0                                          # видео пикселінен сурет пикселіне
PITCH = N / 7.0
yy, xx = np.mgrid[0:N, 0:N] + 0.5
CI, RI = np.minimum((xx / PITCH).astype(int), 6), np.minimum((yy / PITCH).astype(int), 6)
DX, DY = np.abs(xx - (CI + 0.5) * PITCH), np.abs(yy - (RI + 0.5) * PITCH)

def squares(half, corner):
    h = half[RI, CI] * S
    r = np.minimum(corner * S, h)
    qx, qy = DX - h + r, DY - h + r
    d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
    return np.clip(0.5 - d, 0, 1) * (h > 0)

REST = squares(np.full((7, 7), K['restHalf']), K['restCorner'])[..., None] * np.array(K['restColor'], float)

def draw(level):
    on = level > 0
    color = np.stack([np.interp(level, K['levels'], [c[i] for c in K['color']]) for i in range(3)], -1)
    lit = squares(np.where(on, np.interp(level, K['sizeLevels'], K['halfSize']), 0), K['corner'])
    glow = gaussian_filter(lit * (np.interp(level, K['sizeLevels'], K['glow']) * on)[RI, CI], K['glowSigma'] * S).clip(0, 1)[..., None]
    im = REST * (1 - glow) + np.array(K['glowColor'], float) * glow
    im = im * (1 - lit[..., None]) + color[RI, CI] * lit[..., None]
    return im.reshape(SIZE, SS, SIZE, SS, 3).mean((1, 3))

def sheet(levels, cols, name):
    rows = -(-len(levels) // cols)
    out = np.zeros((rows * SIZE, cols * SIZE, 3))
    for i, lv in enumerate(levels):
        y, x = divmod(i, cols)
        out[y * SIZE:(y + 1) * SIZE, x * SIZE:(x + 1) * SIZE] = draw(lv)
    path = os.path.join(HERE, '..', '..', 'assets', 'thinking', name)
    # 256 түске дейін қысқартылады: файл 3–4 есе кіші, айырмасы 255-тен ең көбі 6 (көзге көрінбейді).
    im = Image.fromarray(out.round().clip(0, 255).astype(np.uint8))
    im.quantize(256, method=Image.Quantize.MAXCOVERAGE, kmeans=2, dither=Image.Dither.NONE).save(path, optimize=True)
    print(name, out.shape[1], 'x', out.shape[0], os.path.getsize(path) // 1024, 'KB')

dist = lambda r, c: str((r - 3) ** 2 + (c - 3) ** 2)
ring = np.array([[[D['ring'][dist(r, c)][t] for c in range(7)] for r in range(7)] for t in range(80)])
walk = np.array(D['walk']).transpose(2, 0, 1)
sheet(ring, 10, 'ring.png')
sheet(walk, 16, 'walk.png')
