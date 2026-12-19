export const ease = [0.22, 1, 0.36, 1] as const;

export const pct = (v: number | null | undefined, d = 1) => (v == null ? 'NA' : `${(100 * v).toFixed(d)}%`);
export const f3 = (v: number | null | undefined) => (v == null ? 'NA' : v.toFixed(3));
export const ci = (e: number[] | null | undefined, fmt: (v: number) => string = f3) =>
  e ? `${fmt(e[1])} – ${fmt(e[2])}` : 'not supported';
