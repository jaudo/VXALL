import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Backdrop, Mark, Scene } from './Backdrop';
import { call, copy } from './bridge';
import { Builds } from './Builds';
import { Icon, Row, Segmented, Switch, type Option } from './controls';
import type { Build, BuildsAnswer, Choice, Closed, Described, Hidden, Init, Played, Session, Stats, Status } from './types';

type Tab = 'graphics' | 'display' | 'builds' | 'sessions' | 'advanced';
const TABS: [Tab, string][] = [
  ['graphics', 'Graphics'],
  ['display', 'Display & input'],
  ['builds', 'Builds'],
  ['sessions', 'Sessions'],
  ['advanced', 'Advanced'],
];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function clock(seconds: number) {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = String(seconds % 60).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`;
}

// "2026-11-30_134259-coast-main" -> "30 Nov, 13:42"
function when(session: string) {
  const found = /^(\d{4})-(\d\d)-(\d\d)_(\d\d)(\d\d)/.exec(session);
  if (!found) return session;
  return `${Number(found[3])} ${MONTHS[Number(found[2]) - 1]}, ${found[4]}:${found[5]}`;
}

function size(text: string) {
  return text.replace('x', ' × ');
}

// For pictures of the page in a browser: ?tab=sessions&set=build:coast,rt_main:true (&confirm: the close question;
// &folder=/a/tree: the folder field filled in; &add=/a/tree: that tree added, for this run of the page's server only)
function asked() {
  const query = new URLSearchParams(window.location.search);
  const patch: Record<string, string | boolean> = {};
  for (const part of (query.get('set') ?? '').split(',')) {
    const [name, value] = part.split(':');
    if (name && value !== undefined) patch[name] = value === 'true' ? true : value === 'false' ? false : value;
  }
  return {
    tab: query.get('tab') as Tab | null,
    patch: patch as Partial<Choice>,
    fake: query.get('fake'),
    confirm: query.has('confirm'),
    folder: query.get('folder') ?? '',
    add: query.get('add'),
  };
}

export function App() {
  const [init, setInit] = useState<Init | null>(null);
  const [builds, setBuilds] = useState<Build[]>([]);
  const [hiddenBuilds, setHiddenBuilds] = useState<Hidden[]>([]);
  const [choice, setChoice] = useState<Choice | null>(null);
  const [described, setDescribed] = useState<Described | null>(null);
  const [status, setStatus] = useState<Status | null>(null);
  const [sessions, setSessions] = useState<Session[]>([]);
  const [statsAuto, setStatsAuto] = useState(false);
  const [tab, setTab] = useState<Tab>('graphics');
  const [toast, setToast] = useState('');
  const [problem, setProblem] = useState('');
  const [starting, setStarting] = useState(false);
  const [confirming, setConfirming] = useState(() => asked().confirm);
  const [hidden, setHidden] = useState(document.hidden);
  const current = useRef<Choice | null>(null);
  const turn = useRef(0);
  const was = useRef<Status['state'] | undefined>(undefined);

  const say = useCallback((text: string) => {
    setToast(text);
    window.setTimeout(() => setToast((now) => (now === text ? '' : now)), 2200);
  }, []);

  // Every change goes to the Python side, which answers what the build offers with it.
  const change = useCallback(async (patch: Partial<Choice>) => {
    if (!current.current) return;
    const next = { ...current.current, ...patch };
    current.current = next;
    setChoice(next);
    const mine = ++turn.current;
    try {
      const answer = await call<{ choice: Choice; described: Described }>('describe', next);
      if (mine !== turn.current) return;
      current.current = answer.choice;
      setChoice(answer.choice);
      setDescribed(answer.described);
    } catch (error) {
      setProblem(String(error));
    }
  }, []);

  // The list of builds after a change to it (one added, removed, shown again).
  const listed = useCallback((answer: BuildsAnswer) => {
    turn.current += 1;
    setBuilds(answer.builds);
    setHiddenBuilds(answer.hidden);
    current.current = answer.choice;
    setChoice(answer.choice);
    setDescribed(answer.described);
  }, []);

  useEffect(() => {
    call<Init>('init')
      .then((first) => {
        setInit(first);
        setBuilds(first.builds);
        setHiddenBuilds(first.hidden);
        document.title = first.brand.name;
        current.current = first.choice;
        setChoice(first.choice);
        setDescribed(first.described);
        setStatus(first.status);
        setSessions(first.sessions);
        setStatsAuto(first.stats.auto);
        const { tab: wanted, patch } = asked();
        if (wanted && TABS.some(([key]) => key === wanted)) setTab(wanted);
        if (Object.keys(patch).length) void change(patch);
        const { add } = asked();
        if (add) void call<BuildsAnswer>('builds', { op: 'add', folder: add, choice: first.choice }).then(listed);
      })
      .catch((error) => setProblem(String(error)));
  }, [change, listed]);

  // The game's state, once a second while the window shows; at once when it comes back.
  const state = status?.state;
  useEffect(() => {
    let alive = true;
    const look = async () => {
      try {
        const now = await call<Status>('status', asked().fake);
        if (alive) setStatus(now);
      } catch (error) {
        if (alive) setProblem(String(error));
      }
    };
    const seen = () => {
      setHidden(document.hidden);
      if (!document.hidden) void look();
    };
    const timer = window.setInterval(() => !document.hidden && void look(), 1000);
    document.addEventListener('visibilitychange', seen);
    window.addEventListener('launcher-wake', look);
    return () => {
      alive = false;
      window.clearInterval(timer);
      document.removeEventListener('visibilitychange', seen);
      window.removeEventListener('launcher-wake', look);
    };
  }, []);

  // A game that closed leaves a session: read them again.
  useEffect(() => {
    if (state === 'running') setStarting(false);
    // A question left open when the game ended has nothing to close any more.
    if (state === 'ready' && was.current && was.current !== 'ready') setConfirming(false);
    was.current = state;
    if (state === 'ready' || tab === 'sessions') {
      call<Session[]>('sessions').then(setSessions).catch(() => undefined);
    }
    // A tree built since the last look says so on its card.
    if (tab === 'builds' && current.current) {
      call<BuildsAnswer>('builds', { choice: current.current })
        .then((answer) => setBuilds(answer.builds))
        .catch(() => undefined);
    }
  }, [state, tab]);

  const build = useMemo(() => builds.find((b) => b.key === choice?.build) ?? null, [builds, choice?.build]);

  if (problem && !init) return <div className="fatal">{problem}</div>;
  if (!init || !choice || !described || !status || !build) return <div className="app" />;

  const { offered, why, notes, tags } = described;
  // The stats window reads the session's frame log: no log, no frame figures.
  const statsOpen = Boolean(status?.stats);
  const statsNote = !offered.session
    ? 'This build keeps no frame log: the window shows the card and the processor only.'
    : !choice.session
      ? "Frame figures need “Keep the session's frame rate” (Advanced)."
      : undefined;
  const stats = async (asked: Partial<Stats>) => {
    try {
      const now = await call<Stats>('stats', asked);
      setStatsAuto(now.auto);
      setStatus((before) => (before ? { ...before, stats: now.open } : before));
    } catch (error) {
      say(String(error));
    }
  };
  const running = status.state === 'running';
  const up = running || status.state === 'external';
  const busy = up || starting;

  // The close button's work: the window is asked to close; force ends the process.
  async function closeGame(force: boolean) {
    setConfirming(false);
    try {
      const answer = await call<Closed>('close_game', { force });
      if (answer.message) say(answer.message);
      setStatus(await call<Status>('status', asked().fake));
    } catch (error) {
      say(String(error));
    }
  }

  async function play() {
    if (busy || !current.current) return;
    setStarting(true);
    try {
      const answer = await call<Played>('play', current.current);
      if (!answer.started) {
        setStarting(false);
        if (answer.message) say(answer.message);
      }
      setStatus(await call<Status>('status', asked().fake));
    } catch (error) {
      setStarting(false);
      setProblem(String(error));
    }
  }

  async function copied() {
    say((await copy(described!.command)) ? 'Command copied' : 'Could not copy');
  }

  const upscalers: Option[] = described.upscalers
    .filter((u) => u.state !== 'absent')
    .sort((a, b) => Number(b.key === 'own') - Number(a.key === 'own'))
    .map((u) => ({ key: u.key, label: u.label, off: u.state === 'off', why: u.why }));
  const oneUpscaler = upscalers.filter((u) => !u.off).length < 2;
  const upscalerWhy = oneUpscaler ? (upscalers.find((u) => u.off)?.why ?? 'The only one in this build.') : undefined;
  const rtOn = offered.rt && Boolean(choice[described.vars.rt]);
  const outputName = init.outputs.find((o) => o.key === offered.output)?.label ?? offered.output;
  const renderName = described.render.split('x')[1] + 'p';
  // Your own picture (victory-data/launcher/background.jpg), or the scene drawn here.
  const picture = init.background;
  const last = status.last ?? (sessions.length ? { kind: 'session' as const, code: 0, row: sessions[0], minutes: 0 } : null);

  return (
    <div className={`app${running || hidden ? ' still' : ''}`}>
      <Backdrop picture={picture} />

      <section className="hero">
        <header className="brand">
          {init.brand.mark ? <img className="brand-mark" src={init.brand.mark} alt="" draggable={false} /> : <Mark />}
          <span title={init.brand.long}>{init.brand.mark ? 'Launcher' : init.brand.name}</span>
          <span className="brand-version">v{__VERSION__}</span>
        </header>
        <div className="art" aria-hidden="true">
          {picture ? <img src={picture} alt="" draggable={false} /> : <Scene />}
        </div>

        <div className="hero-body">
          <div className="kicker">
            {build.starred && <Icon name="star" size={13} />}
            {build.starred ? 'Starred build' : 'Build'}
            <span className="kicker-name">{build.short}</span>
          </div>
          <h1 className="sr-only">{init.brand.long}</h1>
          <p className="build-line">{build.label}</p>

          <div className="stats">
            <div className="stat">
              <div className="stat-label">Expected</div>
              <div className="stat-value">
                {described.expected ?? '—'}
                {described.expected !== null && <small>fps</small>}
              </div>
              <div className="stat-about">
                {described.expected !== null
                  ? '3-minute bench on an RX 7900 XTX, these settings'
                  : described.bench !== null
                    ? `Not benched like this (${described.bench} fps at its own settings)`
                    : 'Not benched'}
              </div>
            </div>
            <div className="stat">
              <div className="stat-label">Output</div>
              <div className="stat-value">{outputName}</div>
              <div className="stat-about">{size(offered.output)}</div>
            </div>
            <div className="stat">
              <div className="stat-label">Rendered</div>
              <div className="stat-value">{renderName}</div>
              <div className="stat-about">{size(described.render)}</div>
            </div>
          </div>

          <button type="button" className={`play${busy ? ' busy' : ''}`} onClick={play} disabled={busy} autoFocus>
            {running ? (
              <>
                <span className="live" />
                {status.phase === 'playing' ? 'In game' : status.phase === 'preparing' ? 'Preparing pipelines' : 'Starting'}
                <span className="play-clock">{clock(status.seconds)}</span>
              </>
            ) : status.state === 'external' ? (
              <>
                <span className="live" />
                Game running
              </>
            ) : starting ? (
              'Starting'
            ) : (
              <>
                <Icon name="play" size={20} />
                Play
              </>
            )}
          </button>

          <p className="summary">
            {running
              ? status.line || status.command
              : status.state === 'external'
                ? 'Started outside this window. Close it to play from here.'
                : `${described.rendered}${rtOn ? ', ray tracing on' : ''}.`}
          </p>

          {up && (
            <div className="stop" role="group" aria-label="Close the game">
              {status.closing === 'gone' ? (
                <span className="stop-note">Game closed. Writing the session report.</span>
              ) : status.closing === 'asked' ? (
                <span className="stop-note">
                  <span className="wait" />
                  Closing the game
                </span>
              ) : status.closing === 'stuck' ? (
                <>
                  <span className="stop-note warn">The game did not close. A forced stop ends it at once.</span>
                  <button type="button" className="ghost danger" onClick={() => closeGame(true)}>
                    Force stop
                  </button>
                  <button type="button" className="ghost" onClick={() => closeGame(false)}>
                    Ask again
                  </button>
                </>
              ) : confirming ? (
                <>
                  <span className="stop-note">Close the game? Progress since the last save is lost.</span>
                  <button type="button" className="ghost danger" onClick={() => closeGame(false)}>
                    Close
                  </button>
                  <button type="button" className="ghost" onClick={() => setConfirming(false)}>
                    Cancel
                  </button>
                </>
              ) : (
                <button type="button" className="ghost" onClick={() => setConfirming(true)}>
                  <Icon name="close" size={14} />
                  Close the game
                </button>
              )}
            </div>
          )}

          {!running && last && <LastCard last={last} fresh={Boolean(status.last)} />}
        </div>
      </section>

      <section className="panel">
        <nav className="tabs" role="tablist">
          {TABS.map(([key, label]) => (
            <button key={key} type="button" role="tab" aria-selected={tab === key} className={tab === key ? 'tab picked' : 'tab'} onClick={() => setTab(key)}>
              {label}
            </button>
          ))}
        </nav>

        <div className="panel-body" role="tabpanel">
          {tab === 'graphics' && (
            <>
              <h2>Picture</h2>
              <Row title="Resolution" about="The size the game puts on screen." why={why.output}>
                <Segmented label="Resolution" options={init.outputs} value={offered.output} disabled={!offered.output_choice} onPick={(key) => change({ output: key })} />
              </Row>
              <Row
                title="Detail level"
                about="Upstream's presets: shadows, draw distance, trees, grass and fog together. Potato is the lightest."
                note={notes.detail}
                why={why.detail}
                tag={tags.detail}
              >
                <Segmented label="Detail level" options={init.details} value={choice.detail} disabled={!offered.detail} onPick={(key) => change({ detail: key })} />
              </Row>
              <Row title="Console detail" about="Series X: more detail. Series S: lighter." why={why.console}>
                <Segmented
                  label="Console detail"
                  options={init.consoles.map((c) => ({ key: c.key, label: c.label.replace(/\s*\(.*\)/, '') }))}
                  value={offered.console}
                  disabled={!offered.console_choice}
                  onPick={(key) => change({ consoles: { ...choice.consoles, [choice.build]: key } })}
                />
              </Row>

              <h2>Upscaling</h2>
              <Row title="Upscaler" about="What takes the rendered picture to the output size." note={notes.upscaler} why={upscalerWhy} tag={tags.upscaler}>
                <Segmented label="Upscaler" options={upscalers} value={offered.upscaler} disabled={oneUpscaler} onPick={(key) => change({ [described.vars.upscaler]: key } as Partial<Choice>)} />
              </Row>
              <Row title="FSR quality" about="Lower renders fewer pixels: faster, softer." why={why.preset}>
                <Segmented label="FSR quality" options={init.presets} value={choice.preset} disabled={!offered.preset} onPick={(key) => change({ preset: key })} />
              </Row>
              <Row
                title="FSR 4 shade"
                about="FSR 4's build for RX 7000 cards makes shaded places darker. Brighter brings most of it back; As without FSR all of it. The upscaling only, not frame generation."
                note={notes.fsr_shade}
                why={why.fsr_shade}
                tag={tags.fsr_shade}
              >
                <Segmented label="FSR 4 shade" options={init.fsr_shades} value={choice.fsr_shade} disabled={!offered.fsr_shade} onPick={(key) => change({ fsr_shade: key })} />
              </Row>
              <Row title="Render scale" about="The share of the output size the game renders." why={why.scale}>
                <Segmented label="Render scale" options={init.scales} value={choice.scale} disabled={!offered.scale} onPick={(key) => change({ scale: key })} />
              </Row>

              <h2>Effects</h2>
              <Row title="Ray tracing" about="Much more work for the card." note={notes.rt} why={why.rt}>
                <Switch label="Ray tracing" on={rtOn} disabled={!offered.rt} onChange={(on) => change({ [described.vars.rt]: on } as Partial<Choice>)} />
              </Row>
              <Row title="Frame generation" about="About twice the frames on screen." why={why.framegen}>
                <Switch label="Frame generation" on={offered.framegen && choice.framegen} disabled={!offered.framegen} onChange={(on) => change({ framegen: on })} />
              </Row>
              <Row
                title="Direct frame generation"
                about="Generated frames go straight to the screen, without the extra swap chain: may cut latency."
                why={why.fg_direct}
                tag={tags.fg_direct}
              >
                <Switch label="Direct frame generation" on={offered.fg_direct && choice.fg_direct} disabled={!offered.fg_direct} onChange={(on) => change({ fg_direct: on })} />
              </Row>
              <Row title="Frame cap" about="The most frames a second the game makes." why={why.fps_cap} tag={tags.fps_cap}>
                <Segmented label="Frame cap" options={init.fps_caps} value={choice.fps_cap} disabled={!offered.fps_cap} onPick={(key) => change({ fps_cap: key })} />
              </Row>
              <Row title="Dust and particle light" about="How bright dust and particles glow indoors, against the light around them." why={why.dust}>
                <Segmented label="Dust and particle light" options={init.dusts} value={choice.dust} disabled={!offered.dust} onPick={(key) => change({ dust: key })} />
              </Row>
              <Row
                title="Glass fixes"
                about="No screen-door speckle on glass, lighter dirt on windows."
                note={notes.glass}
                why={why.glass}
                tag={tags.glass}
              >
                <Switch label="Glass fixes" on={offered.glass && choice.glass} disabled={!offered.glass} onChange={(on) => change({ glass: on })} />
              </Row>
            </>
          )}

          {tab === 'display' && (
            <>
              <h2>Window</h2>
              <Row title="Borderless full screen" about="The picture fitted to the screen." why={why.fullscreen} tag={tags.fullscreen}>
                <Switch label="Borderless full screen" on={offered.fullscreen && choice.fullscreen} disabled={!offered.fullscreen} onChange={(on) => change({ fullscreen: on })} />
              </Row>
              <h2>Stats</h2>
              <Row
                title="Stats panel"
                about="Frame rate, frame times and load, drawn in a corner of the game. F3 hides or shows it while you play."
                note={notes.panel}
              >
                <Segmented label="Stats panel" options={init.panels} value={choice.panel} onPick={(key) => change({ panel: key })} />
              </Row>
              <Row
                title="Stats window"
                about="The same figures and more in a floating window of its own, for the second screen: a frame time graph, the lows, the card and the processor. Drag it where you want it; right click for compact, size and always on top."
                note={statsNote}
              >
                <button type="button" className="ghost" onClick={() => stats({ open: !statsOpen })}>
                  {statsOpen ? 'Close it' : 'Open now'}
                </button>
              </Row>
              <Row title="Open it with Play" about="The stats window opens when the game starts and closes with it.">
                <Switch label="Open the stats window with Play" on={statsAuto} onChange={(on) => stats({ auto: on })} />
              </Row>
              <h2>Input</h2>
              <Row title="Keyboard and mouse look" about="Grabs the mouse; F2, F6 or ` frees it." why={why.mouse}>
                <Switch label="Keyboard and mouse look" on={offered.mouse && choice.mouse} disabled={!offered.mouse} onChange={(on) => change({ mouse: on })} />
              </Row>
              <Row title="PC keyboard layout" about="WASD to move, the mouse to look once locked (F2, F6 or `); Esc frees it." why={why.kbm_pc} tag={tags.kbm_pc}>
                <Switch label="PC keyboard layout" on={offered.kbm_pc && choice.kbm_pc} disabled={!offered.kbm_pc} onChange={(on) => change({ kbm_pc: on })} />
              </Row>
              <h2>Controller</h2>
              <Row title="Controller" about="DualSense on USB: light bar, adaptive triggers and haptics. DualShock 4: light bar." why={why.pad} tag={tags.pad}>
                <Segmented label="Controller" options={init.pads} value={choice.pad} disabled={!offered.pad} onPick={(key) => change({ pad: key })} />
              </Row>
              <Row title="Rumble" about="The strength of the motors of a Sony controller." why={why.rumble}>
                <Segmented label="Rumble" options={init.rumbles} value={choice.rumble} disabled={!offered.rumble} onPick={(key) => change({ rumble: key })} />
              </Row>
              <h2>Start</h2>
              <Row title="Skip the intro" about="Straight past the logos and the intro film." why={why.skip_intro}>
                <Switch label="Skip the intro" on={offered.skip_intro && choice.skip_intro} disabled={!offered.skip_intro} onChange={(on) => change({ skip_intro: on })} />
              </Row>
            </>
          )}

          {tab === 'builds' && (
            <Builds
              builds={builds}
              hidden={hiddenBuilds}
              catalog={init.catalog}
              picker={init.picker}
              choice={choice}
              first={asked().folder}
              onPick={(key) => change({ build: key })}
              onAnswer={listed}
              say={say}
            />
          )}

          {tab === 'sessions' && <Sessions rows={sessions} onFolder={() => call('open_sessions')} />}

          {tab === 'advanced' && (
            <>
              <h2>At start</h2>
              <Row title="Prepare pipelines" about="Fewer stutters, a slower start." why={why.prepare}>
                <Switch label="Prepare pipelines" on={offered.prepare && choice.prepare} disabled={!offered.prepare} onChange={(on) => change({ prepare: on })} />
              </Row>
              <Row title="Keep the session's frame rate" about="A line per frame; the result shows here when the game closes." why={why.session}>
                <Switch label="Keep the session's frame rate" on={offered.session && choice.session} disabled={!offered.session} onChange={(on) => change({ session: on })} />
              </Row>
              <h2>Driver</h2>
              <Row
                title="Driver work lists in system memory"
                about="RADV's nosam: the driver keeps its command buffers and uploads in system memory instead of on the card. Upstream turns it on; the RDNA3 fork turns it off for less flicker on RX 7000."
                why={why.nosam}
              >
                <Switch label="Driver work lists in system memory (nosam)" on={offered.nosam && choice.nosam} disabled={!offered.nosam} onChange={(on) => change({ nosam: on })} />
              </Row>
              <h2>Memory</h2>
              <Row
                title="Streaming memory"
                about="The game's texture streaming cache on Series X, 6236 MiB of RAM; 3977 MiB is Series S's. Smaller for PCs with 16 GB of RAM."
                note={notes.tile_heap}
                why={why.tile_heap}
                tag={tags.tile_heap}
              >
                <Segmented label="Streaming memory" options={init.tile_heaps} value={choice.tile_heap} disabled={!offered.tile_heap} onPick={(key) => change({ tile_heap: key })} />
              </Row>
              <h2>Experimental</h2>
              <Row title="Keep command memory" about="The game's command memory is kept instead of made again as it ages, while the card's memory is within its budget." why={why.keep_cmd} tag={tags.keep_cmd}>
                <Switch label="Keep command memory" on={offered.keep_cmd && choice.keep_cmd} disabled={!offered.keep_cmd} onChange={(on) => change({ keep_cmd: on })} />
              </Row>
              <Row title="Joined GPU submissions" about="A submission's joined parts go to the card in one call: fewer submissions to the kernel each frame. Needs enhanced barriers." why={why.one_call} tag={tags.one_call}>
                <Switch label="Joined GPU submissions" on={offered.one_call && choice.one_call} disabled={!offered.one_call} onChange={(on) => change({ one_call: on })} />
              </Row>
              <Row title="Faster buffer lookup" about="Shaders read buffers by the range their record carries." note={notes.rec_ranges} why={why.rec_ranges} tag={tags.rec_ranges}>
                <Switch label="Faster buffer lookup" on={offered.rec_ranges && choice.rec_ranges} disabled={!offered.rec_ranges} onChange={(on) => change({ rec_ranges: on })} />
              </Row>
              <Row title="Faster texture lookup" about="Shaders find a texture where its record says instead of looking it up by key." note={notes.rec_places} why={why.rec_places} tag={tags.rec_places}>
                <Segmented label="Faster texture lookup" options={init.record_places} value={choice.rec_places} disabled={!offered.rec_places} onPick={(key) => change({ rec_places: key })} />
              </Row>
              <h2>This build</h2>
              <dl className="facts">
                <dt>Tree</dt>
                <dd>{described.facts.tree}</dd>
                <dt>Commit</dt>
                <dd>{described.facts.commit ? `${described.facts.commit}  ${described.facts.subject}` : '—'}</dd>
                <dt>Built</dt>
                <dd>{described.facts.built ?? 'Not built'}</dd>
                <dt>Launcher</dt>
                <dd>./{described.script}</dd>
                <dt>Session name</dt>
                <dd>{offered.session && choice.session ? (described.profile ?? "the launcher's own") : '—'}</dd>
              </dl>
              <h2>Files</h2>
              <div className="buttons">
                <button type="button" className="ghost" onClick={() => call('open_sessions')}>
                  <Icon name="folder" />
                  Sessions folder
                </button>
                <button type="button" className="ghost" onClick={async () => !(await call<boolean>('open_log')) && say('No output yet: nothing was started from here')}>
                  <Icon name="file" />
                  Output of the last start
                </button>
              </div>
              <p className="small">The window before this one is still there: ./victory-gui.py</p>
            </>
          )}
        </div>

        <footer className="command">
          <span className="command-prompt">$</span>
          <code title={described.command}>{described.command}</code>
          <button type="button" className="ghost" onClick={copied}>
            <Icon name="copy" />
            Copy
          </button>
        </footer>
      </section>

      {problem && (
        <div className="toast bad" role="alert" onClick={() => setProblem('')}>
          {problem}
        </div>
      )}
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </div>
  );
}

function LastCard(props: { last: NonNullable<Status['last']>; fresh: boolean }) {
  const { last, fresh } = props;
  const row = last.row;
  if (!row) {
    return (
      <div className="last">
        <div className="last-title">{last.code ? `The launcher ended with code ${last.code}` : 'The game closed'}</div>
        <div className="last-about">
          {last.code ? `${last.line ? `${last.line} ` : ''}Its output is under Advanced.` : 'No session was kept.'}
        </div>
      </div>
    );
  }
  return (
    <div className={fresh ? 'last fresh' : 'last'}>
      <div className="last-title">
        {fresh ? 'This session' : 'Last session'}
        <span>{when(row.session)}</span>
      </div>
      <div className="last-about">
        <code>{row.profile}</code> · {row.world_min} min in the world
      </div>
      <div className="last-figures">
        <Figure label="Average" value={row.avg} unit="fps" />
        <Figure label="10% low" value={row.low10} unit="fps" />
        <Figure label="Median" value={row.median} unit="fps" />
        <Figure label="Hitches" value={row.hitches_min} unit="/ min" />
      </div>
    </div>
  );
}

function Figure(props: { label: string; value: string; unit: string }) {
  return (
    <div className="figure">
      <div className="figure-value">
        {props.value}
        <small>{props.unit}</small>
      </div>
      <div className="figure-label">{props.label}</div>
    </div>
  );
}

function Sessions(props: { rows: Session[]; onFolder: () => void }) {
  const { rows } = props;
  const top = Math.max(1, ...rows.map((r) => Number(r.top10) || 0));
  return (
    <div className="sessions">
      <div className="sessions-head">
        <p className="small">
          Rendered frames in the world only: menus, the map and loading screens are left out. 10% low and 1% low are the slowest 10% and 1% of frames, averaged. Hitches are frames of 50 ms or more. On screen
          counts generated frames too.
        </p>
        <button type="button" className="ghost" onClick={props.onFolder}>
          <Icon name="folder" />
          Open folder
        </button>
      </div>
      {rows.length === 0 ? (
        <p className="empty">No sessions yet. Play once with "Keep the session's frame rate" on.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th className="left">Session</th>
              <th className="left">Profile</th>
              <th>Min</th>
              <th className="left wide">Average fps</th>
              <th>10%<br />low</th>
              <th>1%<br />low</th>
              <th>Median</th>
              <th>Hitches<br />/ min</th>
              <th>On<br />screen</th>
              <th>Errors</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.session}>
                <td className="left">{when(r.session)}</td>
                <td className="left profile">{r.profile}</td>
                <td>{r.world_min}</td>
                <td className="left wide">
                  <span className="bar">
                    <span className="bar-fill" style={{ width: `${Math.min(100, (100 * (Number(r.avg) || 0)) / top)}%` }} />
                    <span className="bar-low" style={{ left: `${Math.min(100, (100 * (Number(r.low10) || 0)) / top)}%` }} />
                  </span>
                  <b>{r.avg}</b>
                </td>
                <td>{r.low10}</td>
                <td>{r.low1}</td>
                <td>{r.median}</td>
                <td>{r.hitches_min}</td>
                <td>{r.screen_avg === '-' ? '—' : r.screen_avg}</td>
                <td className={r.errors !== '0' ? 'warn' : undefined}>{r.errors}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
