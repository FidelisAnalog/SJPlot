import { createHash } from 'node:crypto';
import { copyFileSync, mkdirSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The app is built as one script that defines SJPlot.mount(element), for a page on myhi.fi.
//
//   dist/embed/sjplot.js          the app
//   dist/embed/python/SJPlot.py   the engine, fetched by the app at run time from next to the script
//
// The engine is the repo's root SJPlot.py. Its address carries a tag made from its contents, so a
// new page never runs against an old cached copy of it.

const here = dirname(fileURLToPath(import.meta.url));
const OUT = 'dist/embed';
const ENGINE = resolve(here, '../SJPlot.py');
const engineSource = readFileSync(ENGINE);
const engineTag = createHash('sha256').update(engineSource).digest('hex').slice(0, 12);
// SJPlot's version, as the engine states it. The page sends it with its usage events.
const version = /^__version__ = "([^"]+)"/m.exec(engineSource.toString('utf8'))?.[1];
if (!version) throw new Error('No __version__ was found in SJPlot.py.');

function copyEngine() {
  return {
    name: 'copy-engine',
    closeBundle() {
      const target = resolve(here, OUT, 'python/SJPlot.py');
      mkdirSync(dirname(target), { recursive: true });
      copyFileSync(ENGINE, target);
    },
  };
}

export default defineConfig({
  plugins: [react(), copyEngine()],
  publicDir: false,
  // A library build leaves process.env.NODE_ENV alone; React needs it fixed to get its production build.
  define: {
    'process.env.NODE_ENV': JSON.stringify('production'),
    __ENGINE_TAG__: JSON.stringify(engineTag),
    __SJPLOT_VERSION__: JSON.stringify(version),
  },
  build: {
    outDir: OUT,
    emptyOutDir: true,
    lib: {
      entry: resolve(here, 'src/embed.jsx'),
      name: 'SJPlot',
      formats: ['iife'],
      fileName: () => 'sjplot.js',
    },
  },
});
