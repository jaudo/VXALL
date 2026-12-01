import { useEffect, useState } from 'react';
import { call, copy } from './bridge';
import { Icon } from './controls';
import type { Build, BuildsAnswer, Choice, Hidden, Listed } from './types';

// The Builds tab: the builds as cards, one way to add a tree of your own
// (its folder), and the trees worth cloning. Every change to the list is
// made on the Python side, which answers the list as it stands after.

export function Builds(props: {
  builds: Build[];
  hidden: Hidden[];
  catalog: Listed[];
  picker: boolean;
  choice: Choice;
  first: string;
  onPick: (key: string) => void;
  onAnswer: (answer: BuildsAnswer) => void;
  say: (text: string) => void;
}) {
  const { builds, hidden, catalog, choice } = props;
  const [folder, setFolder] = useState(props.first);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  // The window's folder dialog answers with an event.
  useEffect(() => {
    const picked = (event: Event) => {
      const path = (event as CustomEvent<string>).detail;
      if (typeof path === 'string') {
        setFolder(path);
        setNote(null);
      }
    };
    window.addEventListener('launcher-folder', picked);
    return () => window.removeEventListener('launcher-folder', picked);
  }, []);

  async function ask(asked: Record<string, unknown>, quiet = false) {
    setBusy(true);
    try {
      const answer = await call<BuildsAnswer>('builds', { ...asked, choice });
      props.onAnswer(answer);
      if (asked.op === 'add') {
        setNote({ ok: answer.ok, text: answer.message });
        if (answer.ok) setFolder('');
      } else if (answer.message && !quiet) {
        props.say(answer.message);
      }
    } catch (error) {
      setNote({ ok: false, text: String(error) });
    } finally {
      setBusy(false);
    }
  }

  const listed = (one: Listed) => builds.some((b) => b.added && b.short === one.name);

  return (
    <div className="builds-tab">
      <div className="builds">
        {builds.map((b) => (
          <BuildCard key={b.key} build={b} picked={b.key === choice.build} onPick={() => props.onPick(b.key)} onRemove={() => ask({ op: 'remove', key: b.key })} />
        ))}
      </div>

      {hidden.length > 0 && (
        <div className="builds-hidden">
          <span>
            {hidden.length === 1 ? '1 build hidden: ' : `${hidden.length} builds hidden: `}
            {hidden.map((h) => h.short).join(', ')}
          </span>
          <button type="button" className="ghost" disabled={busy} onClick={() => ask({ op: 'restore' })}>
            Show {hidden.length === 1 ? 'it' : 'them'}
          </button>
        </div>
      )}

      <section className="add">
        <h2>Add a build</h2>
        <p className="small">
          A VIctory-xmem tree of your own: give its folder, the one with <code>Cargo.toml</code>. It starts like the starred build, with caches and sessions of its
          own. Nothing in the folder is changed.
        </p>
        <form
          className="add-row"
          onSubmit={(event) => {
            event.preventDefault();
            if (!busy) void ask({ op: 'add', folder });
          }}
        >
          <input
            type="text"
            value={folder}
            placeholder="/path/to/the/tree"
            spellCheck={false}
            autoComplete="off"
            aria-label="The build's folder"
            onChange={(event) => {
              setFolder(event.target.value);
              setNote(null);
            }}
          />
          {props.picker && (
            <button type="button" className="ghost" disabled={busy} onClick={() => ask({ op: 'pick' }, true)}>
              <Icon name="folder" />
              Browse
            </button>
          )}
          <button type="submit" className="ghost strong" disabled={busy || !folder.trim()}>
            <Icon name="plus" />
            Add build
          </button>
        </form>
        {note && note.text && <p className={note.ok ? 'add-note' : 'add-note warn'}>{note.text}</p>}
      </section>

      {catalog.length > 0 && (
        <section className="add">
          <h2>Trees on the web</h2>
          <p className="small">
            Cloned and built by you, in a terminal: the three lines under "Copy the steps". Then "Add" puts the tree in the list above. Building takes a few minutes
            and needs the setup done (see the README).
          </p>
          <div className="listed">
            {catalog.map((one) => (
              <div className="listed-row" key={one.name}>
                <div className="listed-text">
                  <div className="listed-title">
                    {one.title}
                    {!one.fits && <span className="tag">another family</span>}
                  </div>
                  <div className="listed-url">{one.url.replace('https://', '')}</div>
                  <div className="listed-note">{one.note}</div>
                  {one.tried && <div className="listed-tried">Here: {one.tried}.</div>}
                </div>
                <div className="listed-buttons">
                  <button type="button" className="ghost" onClick={async () => props.say((await copy(one.steps)) ? 'Steps copied' : 'Could not copy')}>
                    <Icon name="copy" />
                    Copy the steps
                  </button>
                  {one.fits && (
                    <button type="button" className="ghost" disabled={busy || listed(one)} onClick={() => ask({ op: 'add', folder: one.folder, title: one.title })}>
                      <Icon name={listed(one) ? 'check' : 'plus'} />
                      {listed(one) ? 'In the list' : 'Add'}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function BuildCard(props: { build: Build; picked: boolean; onPick: () => void; onRemove: () => void }) {
  const { build, picked } = props;
  const facts = build.facts;
  return (
    <div className={picked ? 'build picked' : 'build'}>
      <button type="button" className="build-pick" aria-pressed={picked} onClick={props.onPick}>
        <div className="build-head">
          <span className="build-name">
            {build.starred && <Icon name="star" size={13} />}
            {build.short}
          </span>
          {build.added && <span className="chip">added</span>}
          {build.bench !== null && <span className="chip">{build.bench} fps</span>}
          {picked && (
            <span className="build-check">
              <Icon name="check" size={13} />
            </span>
          )}
        </div>
        <div className="build-label">{build.label}</div>
        <div className="build-note">{build.has ? `${build.note}. In its source: ${build.has.join(', ') || 'none of the optional switches'}.` : build.note}</div>
        <div className="build-facts">{facts.built ? `${facts.tree} · ${facts.commit ?? 'no git'} · built ${facts.built}` : `${facts.tree} · not built`}</div>
      </button>
      {build.removable && (
        <button type="button" className="build-remove" title={build.added ? 'Take it off the list (its folder stays)' : 'Hide this build (nothing is deleted)'} onClick={props.onRemove}>
          {build.added ? 'Remove' : 'Hide'}
        </button>
      )}
    </div>
  );
}
