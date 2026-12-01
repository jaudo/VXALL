// The pictures of the window. With a picture given (yours, at
// victory-data/launcher/background.jpg, or the one a brand folder brings) it
// is shown out of focus behind everything, for its colours, and sharp at the
// top of the left side (App.tsx). With none, a scene drawn here takes both
// places: a night street map with a shore and one route.

export function Backdrop(props: { picture: string | null }) {
  return (
    <div className="backdrop" aria-hidden="true">
      {props.picture ? <img className="backdrop-picture" src={props.picture} alt="" draggable={false} /> : <div className="backdrop-glow" />}
      <div className="backdrop-shade" />
    </div>
  );
}

export function Scene() {
  return (
    <svg className="scene" viewBox="0 0 800 500" preserveAspectRatio="xMidYMid slice">
      <defs>
        <linearGradient id="scene-night" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#1a2130" />
          <stop offset="1" stopColor="#0a0c12" />
        </linearGradient>
        <pattern id="scene-streets" width="34" height="34" patternUnits="userSpaceOnUse" patternTransform="rotate(-18)">
          <path d="M0 0H34M0 0V34" stroke="#fff" strokeOpacity="0.07" strokeWidth="1" fill="none" />
        </pattern>
        <pattern id="scene-avenues" width="170" height="136" patternUnits="userSpaceOnUse" patternTransform="rotate(-18)">
          <path d="M0 0H170M0 0V136" stroke="#fff" strokeOpacity="0.13" strokeWidth="2.2" fill="none" />
        </pattern>
        <linearGradient id="scene-sea" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#14404a" />
          <stop offset="1" stopColor="#0b1a21" />
        </linearGradient>
        <linearGradient id="scene-route" gradientUnits="userSpaceOnUse" x1="120" y1="420" x2="610" y2="120">
          <stop offset="0" stopColor="#ff6b3d" stopOpacity="0" />
          <stop offset="0.2" stopColor="#ff6b3d" />
          <stop offset="1" stopColor="#ffb86b" />
        </linearGradient>
        <radialGradient id="scene-glow" cx="0.76" cy="0.24" r="0.6">
          <stop offset="0" stopColor="#ff6b3d" stopOpacity="0.34" />
          <stop offset="1" stopColor="#ff6b3d" stopOpacity="0" />
        </radialGradient>
        <mask id="scene-land">
          <rect width="800" height="500" fill="#fff" />
          <path d="M-10 300C90 270 150 330 215 395S300 470 400 492 500 520 540 540H-10Z" fill="#000" />
        </mask>
      </defs>
      <rect width="800" height="500" fill="url(#scene-night)" />
      <g mask="url(#scene-land)">
        <rect width="800" height="500" fill="url(#scene-streets)" />
        <rect width="800" height="500" fill="url(#scene-avenues)" />
      </g>
      <path d="M-10 300C90 270 150 330 215 395S300 470 400 492 500 520 540 540H-10Z" fill="url(#scene-sea)" />
      <path d="M-10 300C90 270 150 330 215 395S300 470 400 492 500 520 540 540" fill="none" stroke="#3fd0c0" strokeOpacity="0.4" strokeWidth="1.5" />
      <path d="M-10 322C82 294 138 350 200 412S284 484 384 508" fill="none" stroke="#3fd0c0" strokeOpacity="0.14" strokeWidth="1" />
      <rect width="800" height="500" fill="url(#scene-glow)" />
      {/* One route along the streets (they lean 18 degrees). */}
      <g className="scene-route">
        <path d="M120 420L282 367L240 238L483 159L470 119L610 73" fill="none" stroke="url(#scene-route)" strokeWidth="4" strokeLinejoin="round" strokeLinecap="round" />
        <circle className="pin-ring" cx="610" cy="73" r="11" fill="none" stroke="#ffb86b" strokeWidth="2" />
        <circle cx="610" cy="73" r="6" fill="#ffb86b" />
      </g>
    </svg>
  );
}

// The small sign beside the name: the route and its pin.
export function Mark() {
  return (
    <svg className="brand-mark" viewBox="0 0 24 24" aria-hidden="true">
      <rect x="1" y="1" width="22" height="22" rx="6" fill="#141a26" stroke="rgba(255,255,255,0.18)" />
      <path d="M5 18.5L10 16.8L8.6 12.4L16.4 9.8" fill="none" stroke="#ff6b3d" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="17.2" cy="7.6" r="2.4" fill="#ffb86b" />
    </svg>
  );
}
