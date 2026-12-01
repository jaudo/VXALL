import { useId, useRef, type KeyboardEvent, type ReactNode } from 'react';

export type Option = { key: string; label: string; off?: boolean; why?: string };

// A row of buttons, one picked. Arrow keys move the pick, as in a radio group.
export function Segmented(props: {
  label: string;
  options: Option[];
  value: string;
  disabled?: boolean;
  onPick: (key: string) => void;
}) {
  const { options, value, disabled, onPick } = props;
  const group = useRef<HTMLDivElement>(null);
  const usable = options.filter((o) => !o.off);

  function keyed(event: KeyboardEvent) {
    const step = event.key === 'ArrowRight' || event.key === 'ArrowDown' ? 1 : event.key === 'ArrowLeft' || event.key === 'ArrowUp' ? -1 : 0;
    if (!step || disabled || !usable.length) return;
    event.preventDefault();
    const at = usable.findIndex((o) => o.key === value);
    const next = usable[(at + step + usable.length) % usable.length];
    onPick(next.key);
    group.current?.querySelector<HTMLButtonElement>(`[data-key="${next.key}"]`)?.focus();
  }

  return (
    <div className="seg" role="radiogroup" aria-label={props.label} aria-disabled={disabled} ref={group} onKeyDown={keyed}>
      {options.map((o) => {
        const picked = o.key === value;
        return (
          <button
            key={o.key}
            type="button"
            role="radio"
            aria-checked={picked}
            data-key={o.key}
            className={picked ? 'seg-item picked' : 'seg-item'}
            disabled={disabled || o.off}
            tabIndex={picked || (!usable.some((u) => u.key === value) && o === usable[0]) ? 0 : -1}
            title={o.off ? o.why : undefined}
            onClick={() => onPick(o.key)}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

export function Switch(props: { label: string; on: boolean; disabled?: boolean; onChange: (on: boolean) => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={props.on}
      aria-label={props.label}
      className={props.on ? 'switch on' : 'switch'}
      disabled={props.disabled}
      onClick={() => props.onChange(!props.on)}
    >
      <span className="knob" />
    </button>
  );
}

// A setting: its name and what it does on the left, its control on the right.
// A greyed setting says why in place of what it does.
export function Row(props: { title: string; about?: string; note?: string; why?: string; tag?: string; children: ReactNode }) {
  const id = useId();
  const off = Boolean(props.why);
  return (
    <div className={off ? 'row off' : 'row'} aria-labelledby={id}>
      <div className="row-text">
        <div className="row-title" id={id}>
          {props.title}
          {props.tag && !off && <span className="tag">{props.tag}</span>}
        </div>
        {off ? (
          <div className="row-why">
            <Icon name="lock" />
            {props.why}
          </div>
        ) : (
          <>
            {props.about && <div className="row-about">{props.about}</div>}
            {props.note && <div className="row-note">{props.note}</div>}
          </>
        )}
      </div>
      <div className="row-control">{props.children}</div>
    </div>
  );
}

const PATHS: Record<string, ReactNode> = {
  star: <path d="M12 2.6l2.9 5.9 6.5.9-4.7 4.6 1.1 6.5L12 17.4l-5.8 3.1 1.1-6.5L2.6 9.4l6.5-.9z" fill="currentColor" stroke="none" />,
  play: <path d="M7 4.5v15l13-7.5z" fill="currentColor" stroke="none" />,
  copy: (
    <>
      <rect x="9" y="9" width="11" height="11" rx="2" />
      <path d="M5 15V6a2 2 0 0 1 2-2h8" />
    </>
  ),
  folder: <path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />,
  lock: (
    <>
      <rect x="5" y="11" width="14" height="9" rx="2" />
      <path d="M8 11V8a4 4 0 0 1 8 0v3" />
    </>
  ),
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />,
  plus: <path d="M12 5v14M5 12h14" />,
  close: <path d="M6.5 6.5l11 11M17.5 6.5l-11 11" />,
  file: (
    <>
      <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
      <path d="M14 3v5h5" />
    </>
  ),
};

export function Icon(props: { name: keyof typeof PATHS | string; size?: number }) {
  const size = props.size ?? 14;
  return (
    <svg className="icon" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {PATHS[props.name]}
    </svg>
  );
}
