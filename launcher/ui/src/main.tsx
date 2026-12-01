import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import archivo from '@fontsource-variable/archivo/files/archivo-latin-wdth-normal.woff2?inline';
import inter from '@fontsource-variable/inter/files/inter-latin-wght-normal.woff2?inline';
import { App } from './App';
import './styles.css';

// The two typefaces travel inside the page (SIL Open Font License): nothing is fetched.
const faces = document.createElement('style');
faces.textContent = `
@font-face { font-family: "Archivo"; src: url(${archivo}) format("woff2"); font-weight: 100 900; font-stretch: 62% 125%; font-display: block; }
@font-face { font-family: "Inter"; src: url(${inter}) format("woff2"); font-weight: 100 900; font-display: block; }`;
document.head.appendChild(faces);

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
