export type Part = [kind: 'same' | 'cut' | 'added' | 'gap', text: string];
export interface Edit {
  source: string;
  id: string;
  title: string;
  url: string;
  seen: string;
  silent: boolean;
  dated: string | null;
  updated: string | null;
  fields: { name: string; parts: Part[] }[];
}
export interface Holding {
  id: string;
  name: string;
  agency: string;
  total: number;
  undated: number;
  years: [number, number][];
  home: string;
}
export interface Pair {
  title: string;
  uk: string;
  fr: string;
  days: number;
  url: string;
  fr_url: string;
}
export interface Good {
  id: string;
  day: string;
  name: string;
  aisle: string;
  hazard: string;
  injuries: string;
  remedy: string;
  units: string;
  url: string;
  file: string;
  w: number;
  h: number;
  cut: boolean;
}
export interface Results {
  shelf: Good[];
  aisles: [name: string, count: number][];
  built: string;
  candles: {
    before: string;
    after: string;
    same_as_lighters: boolean;
    units: string;
    hazard: string;
    url: string;
    lighters_url: string;
    seen: string;
    published: string;
    checked: string;
    fixed: string | null;
  };
  edits: Edit[];
  holdings: Holding[];
  pairs: Pair[];
  fda_delay: [number, number][];
  recent: { since: string; count: number };
}
export type RecentRow = [source: number, title: string, day: string, url: string, hazard: string];
export interface Recent {
  since: string;
  sources: string[];
  rows: RecentRow[];
}

const MONTHS = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];
/** Built from the text, so the date never shifts with the reader's time zone. */
export const day = (iso: string) => {
  const [year, month, date] = iso.split('-').map(Number);
  return `${date} ${MONTHS[month - 1]} ${year}`;
};
export const count = (n: number) => n.toLocaleString('en-US');
export const median = (values: number[]) => {
  const sorted = [...values].sort((a, b) => a - b);
  const half = sorted.length >> 1;
  return sorted.length % 2 ? sorted[half] : (sorted[half - 1] + sorted[half]) / 2;
};
