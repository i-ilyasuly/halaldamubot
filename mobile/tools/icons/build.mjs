// Чат тақырыбының иконкалары (Lucide, ISC лицензиясы). Тізім: topics.json (аты: не туралы).
//   npm pack lucide-static@1.96.0 && tar xzf lucide-static-*.tgz && node tools/icons/build.mjs package/icons
// Жазады: src/chat/topicPaths.ts (қосымша) және ../chat_icons.json (сервер: модель тек осы тізімнен таңдайды).
import fs from 'node:fs';
import path from 'node:path';
const here = import.meta.dirname, src = process.argv[2];
const topics = JSON.parse(fs.readFileSync(path.join(here, 'topics.json'), 'utf8'));
const num = (a, k, d = 0) => Number(a[k] ?? d);
const circle = (x, y, rx, ry) => `M${x - rx} ${y}a${rx} ${ry} 0 1 0 ${2 * rx} 0a${rx} ${ry} 0 1 0 ${-2 * rx} 0`;
function shape(tag, a) {
  if (tag === 'path') return a.d;
  if (tag === 'circle') return circle(num(a, 'cx'), num(a, 'cy'), num(a, 'r'), num(a, 'r'));
  if (tag === 'ellipse') return circle(num(a, 'cx'), num(a, 'cy'), num(a, 'rx'), num(a, 'ry'));
  if (tag === 'line') return `M${a.x1} ${a.y1}L${a.x2} ${a.y2}`;
  if (tag === 'polyline' || tag === 'polygon') return 'M' + a.points.trim().replace(/\s+/g, ' ') + (tag === 'polygon' ? 'Z' : '');
  if (tag === 'rect') {
    const x = num(a, 'x'), y = num(a, 'y'), w = num(a, 'width'), h = num(a, 'height'), r = num(a, 'rx', a.ry ?? 0);
    const c = (dx, dy) => (r ? `a${r} ${r} 0 0 1 ${dx} ${dy}` : '');
    return `M${x + r} ${y}h${w - 2 * r}${c(r, r)}v${h - 2 * r}${c(-r, r)}h${-(w - 2 * r)}${c(-r, -r)}v${-(h - 2 * r)}${c(r, -r)}Z`;
  }
  throw new Error('белгісіз пішін: ' + tag);
}
const rows = Object.keys(topics).map((name) => {
  const svg = fs.readFileSync(path.join(src, name + '.svg'), 'utf8').replace(/<!--.*?-->/gs, '').replace(/<svg[^>]*>/s, '');
  const d = [...svg.matchAll(/<(\w+)\s([^>]*?)\/>/gs)].map(([, tag, raw]) => shape(tag, Object.fromEntries([...raw.matchAll(/([\w-]+)="([^"]*)"/g)].map((m) => [m[1], m[2]]))));
  if (!d.length) throw new Error('бос иконка: ' + name);
  return `  '${name}': [${d.map((x) => `'${x}'`).join(', ')}],`;
});
fs.writeFileSync(path.join(here, '../../src/chat/topicPaths.ts'), `// Lucide 1.96.0 (ISC). Файлды tools/icons/build.mjs жазады, қолмен өзгертпеңіз.\nexport const TOPIC_PATHS = {\n${rows.join('\n')}\n} as const;\nexport type TopicIconName = keyof typeof TOPIC_PATHS;\n`);
fs.writeFileSync(path.join(here, '../../../chat_icons.json'), JSON.stringify(topics, null, 1) + '\n');
console.log(rows.length, 'иконка');
