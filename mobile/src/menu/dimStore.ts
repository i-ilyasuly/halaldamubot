// Мәзір/хабарлау беті ашық кезде таб-барды да күңгірттеу үшін.
let on = false;
const subs = new Set<() => void>();
export const dimStore = {
  get: () => on,
  set: (v: boolean) => { if (v !== on) { on = v; subs.forEach((f) => f()); } },
  subscribe: (f: () => void) => { subs.add(f); return () => { subs.delete(f); }; },
};
