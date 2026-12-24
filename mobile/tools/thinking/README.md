# Ойлану белгісі (Ш-025)

Үлгі: Патша 2026-12-24 жіберген 4 секундтық видео (1600×1200, 60 кадр/с). Барлық сан сол видеодан кадр-кадрымен өлшенген.

- `curves.json` — 49 нүктенің әр кадрдағы жарықтығы (0 = сөніп тұр) және жарықтыққа сай түсі, өлшемі, сәулесі.
  `ring`: ортадан қашықтық квадраты → 80 кадр (1,33 с). `walk`: [қатар][баған] → 240 кадр (4 с).
- `make.py` — осыдан `assets/thinking/ring.png` мен `walk.png` кадр парақтарын салады (numpy, scipy, pillow керек).
- Түсін өзгерту: `curves.json` ішіндегі `look.color`, `look.glowColor`, `look.restColor`, сосын `python3 tools/thinking/make.py`.
- Жазудың жарығы, жылдамдығы, пилюла өлшемі: `src/thinking/model.ts`.
- Әріп ендері (`src/thinking/metrics.ts`): `ImageFont.truetype('Inter_500Medium.ttf', 2048).getlength('а')`.

Бұрынғы айналатын логотип сақтаулы: `src/components/LogoLoader.tsx`, `assets/loader/`.
