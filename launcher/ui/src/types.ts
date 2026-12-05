// The shapes bridge.py and victory-gui.py's describe() answer with.

export type Choice = {
  build: string;
  output: string;
  upscaler: string;
  upscaler_xmem: string;
  preset: string;
  scale: string;
  panel: string;
  framegen: boolean;
  rt: boolean;
  rt_latest: boolean;
  rt_main: boolean;
  rt_hwrt: boolean;
  rt_next: boolean;
  mouse: boolean;
  fullscreen: boolean;
  prepare: boolean;
  session: boolean;
  detail: string;
  dust: string;
  glass: boolean;
  fps_cap: string;
  fg_direct: boolean;
  pad: string;
  rumble: string;
  kbm_pc: boolean;
  skip_intro: boolean;
  nosam: boolean;
  fsr_shade: string;
  tile_heap: string;
  keep_cmd: boolean;
  one_call: boolean;
  rec_ranges: boolean;
  rec_places: string;
  consoles: Record<string, string>;
};

export type Offered = {
  console: string;
  console_choice: boolean;
  output: string;
  output_choice: boolean;
  upscalers: string[];
  upscaler: string;
  preset: boolean;
  scale: boolean;
  framegen: boolean;
  rt: boolean;
  mouse: boolean;
  fullscreen: boolean;
  prepare: boolean;
  session: boolean;
  detail: boolean;
  dust: boolean;
  glass: boolean;
  fps_cap: boolean;
  fg_direct: boolean;
  pad: boolean;
  rumble: boolean;
  kbm_pc: boolean;
  skip_intro: boolean;
  nosam: boolean;
  fsr_shade: boolean;
  tile_heap: boolean;
  keep_cmd: boolean;
  one_call: boolean;
  rec_ranges: boolean;
  rec_places: boolean;
};

export type Facts = { tree: string; built: string | null; commit: string | null; subject: string | null };

export type Upscaler = { key: string; label: string; state: 'on' | 'off' | 'absent'; why: string };

export type Described = {
  offered: Offered;
  why: Record<string, string>;
  upscalers: Upscaler[];
  vars: { upscaler: keyof Choice; rt: keyof Choice };
  tags: Record<string, string>;
  notes: Record<string, string>;
  rendered: string;
  render: string;
  remarks: string;
  expected: number | null;
  bench: number | null;
  command: string;
  script: string;
  env: Record<string, string>;
  profile: string | null;
  facts: Facts;
};

export type Pair = { key: string; label: string };

export type Build = {
  key: string;
  short: string;
  label: string;
  note: string;
  tree: string;
  starred: boolean;
  facts: Facts;
  bench: number | null;
  // Added from a folder (then "has": what its source has of the optional switches).
  added: boolean;
  removable: boolean;
  has: string[] | null;
};

export type Hidden = { key: string; short: string; label: string };

// A tree worth adding: where it is, and the lines that clone and build it.
export type Listed = { name: string; title: string; by: string; url: string; note: string; tried: string; fits: boolean; folder: string; steps: string };

export type Brand = { name: string; long: string; mark: string | null };

export type BuildsAnswer = { ok: boolean; message: string; builds: Build[]; hidden: Hidden[]; choice: Choice; described: Described };

export type Session = Record<string, string>;

export type Last = { kind: 'session' | 'closed'; code: number; row: Session | null; minutes: number; line?: string };

export type Status = {
  state: 'ready' | 'running' | 'external';
  phase: '' | 'starting' | 'preparing' | 'playing';
  line: string;
  seconds: number;
  command: string;
  last: Last | null;
  stats: boolean;
  // A close asked from here: waiting, not answered in time, or the game left.
  closing: 'no' | 'asked' | 'stuck' | 'gone';
};

export type Closed = { asked: boolean; message: string };

// The stats window: opened with Play, and whether one is open now.
export type Stats = { auto: boolean; open: boolean };

export type Init = {
  brand: Brand;
  builds: Build[];
  hidden: Hidden[];
  catalog: Listed[];
  picker: boolean;
  outputs: Pair[];
  presets: Pair[];
  scales: Pair[];
  panels: Pair[];
  consoles: Pair[];
  details: Pair[];
  dusts: Pair[];
  fps_caps: Pair[];
  pads: Pair[];
  rumbles: Pair[];
  fsr_shades: Pair[];
  tile_heaps: Pair[];
  record_places: Pair[];
  choice: Choice;
  described: Described;
  status: Status;
  sessions: Session[];
  stats: Stats;
  background: string | null;
  folder: string;
};

export type Played = { started: boolean; message: string };
