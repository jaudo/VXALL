import { readFileSync } from 'node:fs';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { viteSingleFile } from 'vite-plugin-singlefile';

// One file out (dist/index.html, scripts, styles and fonts inside it): the
// window loads it from disk, with nothing to fetch.
const version: string = JSON.parse(readFileSync(new URL('./package.json', import.meta.url), 'utf8')).version;

export default defineConfig({
  base: './',
  define: { __VERSION__: JSON.stringify(version) },
  plugins: [react(), viteSingleFile()],
  build: { target: 'es2022' },
});
