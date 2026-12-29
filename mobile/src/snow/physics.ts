// Қардың қозғалысы (Патша, 2026-12-29): ұсақ кристалдар жауады, саусақтан қашады, жазу жолағының үстіне жиналады,
// саусақпен сыпырып түсіруге болады. Бәрі UI ағынында есептеледі, өлшемі dp, уақыты секунд.

/** Бір мезгілде жауып тұратыны және жолақтың үстінде жататыны (ең көбі). */
export const FALL = 24, REST = 72, COUNT = FALL + REST;
const LIFE = 75, MELT = 2.2;           // жатқан ұшқын осынша уақыттан кейін ериді
const FLEE = 66, SWEEP = 24;           // саусақтан қашатын және саусақ сыпыратын аралық
const GRAVITY = 560;

const LAG = 90;                         // пернетақта ашылғандай үлкен жылжуда серіппе осыдан артық созылмайды

const IDLE = 0, FALLING = 1, RESTING = 2, THROWN = 3, MELTING = 4;
export type Flake = { on: number; x: number; y: number; vx: number; vy: number; r: number; vr: number; s: number; v: number; p: number; o: number; age: number; b: number; bv: number };
// b — жатқан ұшқынның өз орнынан ауытқуы: жолақ биіктесе не аласарса, қар оған серіппемен ілеседі; bv — сол ауытқудың жылдамдығы.
export type World = { flakes: Flake[]; floor: number; loose: number; seed: number };
/** floor — жолақтың үстіңгі шеті, left/right/round — оның шеттері мен бұрышының радиусы, dim — жауып тұрғанының күші, fall — қатар жауып тұратынының саны. */
export type Env = { w: number; h: number; floor: number; left: number; right: number; round: number; dim: number; fall?: number };
export type Finger = { on: boolean; x: number; y: number; vx: number; vy: number };

/** Ұшқынның көлденеңі: көрінісі тұрақты, сондықтан нөмірінен шығады. 7–12 dp. */
export const sizeOf = (i: number) => {
  'worklet';
  return 7 + (((i * 37) % 100) / 100) ** 1.6 * 5;
};

function rnd(w: World, a: number, b: number) {
  'worklet';
  w.seed = (w.seed * 16807) % 2147483647;
  return a + (w.seed / 2147483647) * (b - a);
}

function spawn(w: World, f: Flake, env: Env, y: number) {
  'worklet';
  f.on = FALLING; f.x = rnd(w, 0, env.w); f.y = y; f.vx = 0; f.vy = 0;
  f.v = 20 + (f.s - 7) * 3.4 + rnd(w, 0, 12); // ірісі жақын: тезірек түседі
  f.p = rnd(w, 0, 6.28); f.r = rnd(w, 0, 6.28); f.vr = rnd(w, -0.8, 0.8); f.o = 0; f.age = 0; f.b = 0; f.bv = 0;
}

export function createWorld(env: Env, seed: number): World {
  'worklet';
  const w: World = { flakes: [], floor: env.floor, loose: 0, seed: (Math.floor(seed) % 2147483646) + 1 };
  for (let i = 0; i < COUNT; i++) {
    const f: Flake = { on: IDLE, x: 0, y: -99, vx: 0, vy: 0, r: 0, vr: 0, s: sizeOf(i), v: 0, p: 0, o: 0, age: 0, b: 0, bv: 0 };
    w.flakes.push(f);
  }
  // Жиыла шықпайды: алғашқысы бірден, қалғаны біртіндеп келеді. Өлшемі араласуы үшін нөмірлері шашыраңқы алынады.
  for (let i = 0; i < (env.fall ?? FALL); i++) { const f = w.flakes[(i * 41) % COUNT]; spawn(w, f, env, rnd(w, -env.floor * 0.45, env.floor * 0.7)); }
  return w;
}

/** x нүктесінде s ұшқыны қай биіктікке тірелетіні: жолақ не астындағы ұшқындар. below — содан төмен жатқандар ғана есепке алынады. */
function support(w: World, env: Env, x: number, s: number, self: Flake, below: number) {
  'worklet';
  let top = env.floor - s * 0.34;
  for (let i = 0; i < w.flakes.length; i++) {
    const g = w.flakes[i];
    if (g === self || (g.on !== RESTING && g.on !== MELTING) || g.y <= below) continue;
    const dx = Math.abs(g.x - x), reach = (g.s + s) * 0.4;
    if (dx < reach) top = Math.min(top, g.y - Math.sqrt(reach * reach - dx * dx) * 0.72);
  }
  return top;
}

/** Жолақтың үсті: бұрышының дөңгеленген жерінде қар тұрмайды. */
function over(env: Env, x: number) {
  'worklet';
  return x > env.left + env.round * 0.42 && x < env.right - env.round * 0.42;
}

/** Жолақтың шетінен түскен ұшқын оның иығын айналып өтеді: батырмалардың үстімен құламайды. */
function aside(env: Env, f: Flake) {
  'worklet';
  const down = f.y - env.floor, r = env.round;
  if (down < 0 || down > 2 * r + 4 || f.x < env.left || f.x > env.right) return;
  const k = r - Math.min(down, 2 * r - Math.min(down, 2 * r)), inset = r - Math.sqrt(Math.max(0, r * r - k * k)), gap = f.s / 2 + 1;
  if (f.x < (env.left + env.right) / 2) f.x = Math.min(f.x, env.left + inset - gap); else f.x = Math.max(f.x, env.right - inset + gap);
}

/** Ұшқын жерге жетсе, қай жаққа домалайтынын не жататынын шешеді. */
function touchDown(w: World, env: Env, f: Flake, dt: number) {
  'worklet';
  if (!over(env, f.x) || f.y < env.floor - 40 || f.y > env.floor + 5) return;
  const top = support(w, env, f.x, f.s, f, -1e9);
  if (f.y < top) return;
  const step = f.s * 0.55;
  const l = support(w, env, f.x - step, f.s, f, -1e9), r = support(w, env, f.x + step, f.s, f, -1e9);
  const drop = Math.max(l, r) - top;
  if (f.on === THROWN && Math.abs(f.vx) > 45) { f.y = top; f.vy = -Math.abs(f.vy) * 0.22; f.vx *= Math.exp(-0.9 * dt); f.vr = f.vx / 14; return; } // сырғиды
  if (drop > f.s * 0.3) { f.x += (l > r ? -1 : 1) * 46 * dt; f.y = top; f.r += (l > r ? -1 : 1) * 5 * dt; return; }                            // үйіндіден домалайды
  // Сәл шөгіп барып жатады: қатты зат емес, қар.
  f.on = RESTING; f.b = 0; f.bv = Math.min(60, Math.max(0, f.vy + f.v)); f.y = top; f.vx = 0; f.vy = 0; f.age = 0;
}

/** Бір қадам. Орны өзгерген ұшқындардың нөмірін moved-қа жазады. */
export function step(w: World, dt: number, env: Env, finger: Finger, moved: number[]) {
  'worklet';
  const F = w.flakes, shift = env.floor - w.floor;
  let falling = 0, resting = 0, oldest = -1, spare = -1;
  // Мәтін көбейіп, жолақ биіктесе не пернетақта ашылса, қардың жаңа орны бірден белгілі, ал өзі оған серіппемен жетеді:
  // әр ұшқынның серпімі өзінше, сондықтан үйінді толқып барып басылады (Патша, 2026-12-29).
  if (shift) {
    w.floor = env.floor;
    for (let i = 0; i < F.length; i++) {
      const f = F[i];
      if (f.on === RESTING || f.on === MELTING) { f.y += shift; f.b = Math.max(-LAG, Math.min(LAG, f.b - shift)); }
      else if (f.on !== IDLE && shift < 0 && over(env, f.x) && f.y > env.floor && f.y < env.floor - shift + 6) f.y = env.floor - f.s * 0.34; // жолақ астына түсіп қалмайды
    }
  }

  for (let i = 0; i < F.length; i++) {
    const f = F[i];
    if (f.on === IDLE) { spare = i; continue; }
    if (f.b || f.bv) {
      const k = 210 + ((i * 53) % 100) * 2.2;
      f.bv -= (k * f.b + 0.92 * Math.sqrt(k) * f.bv) * dt; f.b += f.bv * dt; f.r += f.bv * dt * 0.02;
      if (Math.abs(f.b) < 0.15 && Math.abs(f.bv) < 3) { f.b = 0; f.bv = 0; }
      moved.push(i);
    }
    const dx = f.x - finger.x, dy = f.y + f.b - finger.y, d = finger.on ? Math.max(1, Math.sqrt(dx * dx + dy * dy)) : 1e9;
    if (f.on === RESTING || f.on === MELTING) {
      if (d < SWEEP + f.s) { // сыпырылды: саусақтың бағытымен ұшады
        const push = 1 - d / (SWEEP + f.s);
        f.on = THROWN; f.o = 1; w.loose = 1; f.y += f.b; f.b = 0; f.bv = 0;
        f.vx = finger.vx * rnd(w, 0.7, 1.05) + (dx / d) * (50 + 90 * push);
        f.vy = Math.min(-50, finger.vy * 0.5 - rnd(w, 60, 190)); f.vr = rnd(w, -9, 9);
      } else if (f.on === RESTING) {
        resting++; f.age += dt;
        if (oldest < 0 || f.age > F[oldest].age) oldest = i;
        if (f.age > LIFE) f.on = MELTING;
        if (f.o < 1) { f.o = Math.min(1, f.o + dt * 3); moved.push(i); }
        continue;
      } else {
        f.o -= dt / MELT; moved.push(i);
        if (f.o <= 0) { f.on = IDLE; f.o = 0; w.loose = 1; }
        continue;
      }
    }
    if (f.on === FALLING) {
      falling++;
      f.p += dt * 1.1; f.r += f.vr * dt;
      if (d < FLEE) { const k = (1 - d / FLEE) * 1500 * dt; f.vx += (dx / d) * k; f.vy += (dy / d) * k; }
      const calm = Math.exp(-2.6 * dt);
      f.vx *= calm; f.vy *= calm;
      f.x += (Math.sin(f.p) * 11 + f.vx) * dt; f.y += (f.v + f.vy) * dt;
      f.o = Math.min(env.dim, f.o + dt * 0.9);
    } else {
      f.vy += GRAVITY * dt; f.vx *= Math.exp(-0.5 * dt);
      f.x += f.vx * dt; f.y += f.vy * dt; f.r += f.vr * dt;
    }
    if (f.y > env.floor + 26) f.o = Math.min(f.o, Math.max(0, 1 - (f.y - env.floor - 26) / Math.max(40, env.h - env.floor - 40)));
    touchDown(w, env, f, dt);
    if (f.on !== RESTING) aside(env, f);
    if (f.y > env.h + 14 || f.x < -40 || f.x > env.w + 40) { f.on = IDLE; f.o = 0; }
    moved.push(i);
  }

  // Орын толса, ең ескісі ериді: қар әрқашан жауып тұрады.
  if (resting >= REST && oldest >= 0) F[oldest].on = MELTING;
  if (falling < (env.fall ?? FALL) && spare >= 0) spawn(w, F[spare], env, rnd(w, -70, -12));

  // Астындағысы кеткендер төмен түседі.
  if (w.loose) {
    w.loose = 0;
    for (let i = 0; i < F.length; i++) {
      const f = F[i];
      if (f.on === RESTING && support(w, env, f.x, f.s, f, f.y + 0.01) > f.y + 1.2) { f.on = THROWN; f.y += f.b; f.b = 0; f.bv = 0; f.vx = 0; f.vy = 0; f.vr = 0; w.loose = 1; }
    }
  }
}

/** Жатқандарының саны мен үйіндінің биіктігі — сынаққа. */
export function measureWorld(w: World) {
  const rest = w.flakes.filter((f) => f.on === RESTING);
  return { falling: w.flakes.filter((f) => f.on === FALLING).length, resting: rest.length, high: rest.length ? w.floor - Math.min(...rest.map((f) => f.y)) : 0, thrown: w.flakes.filter((f) => f.on === THROWN).length };
}
