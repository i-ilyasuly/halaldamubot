// Қосымшаның логотипі: ҚМДБ халал белгісі сканер ұяшығының ішінде (Патша таңдаған 1-нұсқа, 2026-12-27).
// Іске қосу: node tools/logo/build.mjs   (playwright пен chromium керек; қосымшаның өз тәуелділігі емес)
// Өлшем бірлігі: белгішенің көрінетін ені = 100. Android бейімделгіш белгішесінде бұл 108 dp-нің ортаңғы 72 dp-сі.
import { createRequire } from 'node:module';
import { readFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
const { chromium } = createRequire(import.meta.url)('playwright');
const here = dirname(fileURLToPath(import.meta.url)), assets = join(here, '../../assets');
const uri = (f, t) => `data:image/${t};base64,${readFileSync(join(here, f)).toString('base64')}`;
const SEAL = uri('seal.jpg', 'jpeg'), LETTERS = uri('letters.png', 'png');

const GREEN = '#1f6b48', LIGHT = '#f2f4f3';
const H = 33, R = 10.5, ARM = 7, W = 5.4, SEAL_R = 29; // бұрыштардың ең шеті 45 бірлік: дөңгелек пішінде де кесілмейді
const corners = (color, w = W) => [[1, 1], [-1, 1], [1, -1], [-1, -1]].map(([x, y]) =>
  `<path transform="scale(${x} ${y})" d="M${H} ${H - R - ARM}V${H - R}Q${H} ${H} ${H - R} ${H}H${H - R - ARM}" fill="none" stroke="${color}" stroke-width="${w}" stroke-linecap="round"/>`).join('');
const seal = `<clipPath id="s"><circle r="${SEAL_R}"/></clipPath><image href="${SEAL}" x="${-SEAL_R * 1.004}" y="${-SEAL_R * 1.004}" width="${SEAL_R * 2.008}" height="${SEAL_R * 2.008}" clip-path="url(#s)"/>`;
const color = (c) => corners(c) + seal;
// Бір түсті (Android 13 «тақырыпқа сай белгішелер»): сақина, жұлдыз, әріптері ойылған.
const sq = (a, rot) => `<rect x="${-a}" y="${-a}" width="${2 * a}" height="${2 * a}" rx="2" transform="rotate(${rot})" fill="#fff"/>`;
const zoom = 1.32, L = SEAL_R * zoom;
const mono = `${corners('#fff', 5)}<circle r="27.4" fill="none" stroke="#fff" stroke-width="3"/>
  <mask id="m"><g>${sq(16.4, 0)}${sq(16.4, 45)}</g><g style="mix-blend-mode:difference"><image href="${LETTERS}" x="${-L}" y="${-L}" width="${2 * L}" height="${2 * L}"/></g></mask>
  <rect x="-30" y="-30" width="60" height="60" fill="#fff" mask="url(#m)"/>`;

// view — суреттің жиегі қанша бірлікке тең; bg — фоны (жоқ болса мөлдір).
const FULL = 100, ADAPTIVE = 150;
const jobs = [
  ['icon.png', 1024, FULL, color(GREEN), '#ffffff'],
  ['android-icon-foreground.png', 1024, ADAPTIVE, color(GREEN)],
  ['android-icon-monochrome.png', 1024, ADAPTIVE, mono],
  ['splash-icon.png', 1024, FULL, color(GREEN)],
  ['splash-icon-dark.png', 1024, FULL, color(LIGHT)],
  ['favicon.png', 96, 92, color(GREEN), '#ffffff', 22],
  ['store/icon-512.png', 512, FULL, color(GREEN), '#ffffff'],
];
mkdirSync(join(assets, 'store'), { recursive: true });
const browser = await chromium.launch();
for (const [file, px, view, body, bg, rx = 0] of jobs) {
  const page = await browser.newPage({ viewport: { width: px, height: px } });
  const h = view / 2;
  await page.setContent(`<body style="margin:0;background:transparent"><svg xmlns="http://www.w3.org/2000/svg" width="${px}" height="${px}" viewBox="${-h} ${-h} ${view} ${view}" style="display:block">${bg ? `<rect x="${-h}" y="${-h}" width="${view}" height="${view}" rx="${rx}" fill="${bg}"/>` : ''}${body}</svg>`);
  await page.waitForTimeout(150);
  await page.screenshot({ path: join(assets, file), omitBackground: true });
  await page.close();
  console.log(file, px);
}
await browser.close();
