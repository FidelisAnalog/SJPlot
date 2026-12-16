/**
 * Make the manual's pictures of the page, with numbers on its controls.
 *
 *     cd tools/manual && npm ci && node page_pictures.mjs [picture.png ...]
 *
 * With no names, all five. With names, only those are written; the rest of the page is still gone through.
 *
 * Needs Google Chrome, the page built (cd spa && npm ci && npm run build), and the recordings
 * (python3 tools/manual/make_recordings.py). The page loads Python from the web.
 *
 * Each picture is a list of marks: the control a number belongs to, and the side of it with room
 * for the number. The numbers count from 1 in the list's order, which is the order of the list
 * under the picture in MANUAL.md. The page is asked where each control is, so a number moves with
 * its control. A control that cannot be found stops the script: look at what happened to it, and at
 * what the manual says about it, before changing the mark.
 */
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright-core';

const here = path.dirname(fileURLToPath(import.meta.url));
const BUILD = path.resolve(here, '../../spa/dist/embed');
const OUT = path.resolve(here, '../../images/manual');
const recording = (name) => path.join(here, 'recordings', name);
const PICTURES = ['standard.png', 'standard-plot.png', 'advanced.png', 'explorer-files.png', 'explorer-plot.png'];
const wanted = process.argv.slice(2);
const unknown = wanted.filter((name) => !PICTURES.includes(name));
if (unknown.length) throw new Error(`Not a picture of the page: ${unknown.join(', ')}. They are ${PICTURES.join(', ')}.`);
const NOW = new Date('2026-12-16T12:00:00'); // the date on the plots, fixed so the pictures only change when the page does

const PAGE = `<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{margin:0;background:#121212}</style></head>
<body><div id="sjplot" style="padding:24px 32px"></div><script src="/sjplot.js"></script>
<script>SJPlot.mount(document.getElementById('sjplot'))</script></body></html>`;

function serve() {
  const types = { '.js': 'text/javascript', '.py': 'text/plain; charset=utf-8' };
  const server = http.createServer((request, response) => {
    const { pathname } = new URL(request.url, 'http://localhost');
    if (pathname === '/') { response.writeHead(200, { 'content-type': 'text/html' }); response.end(PAGE); return; }
    fs.readFile(path.join(BUILD, path.normalize(pathname)), (error, data) => {
      response.writeHead(error ? 404 : 200, { 'content-type': types[path.extname(pathname)] || 'text/plain' });
      response.end(error ? '' : data);
    });
  });
  return new Promise((resolve) => { server.listen(0, '127.0.0.1', () => resolve(server)); });
}

/** One control, and only one, or the script stops. */
async function only(locator, what) {
  const count = await locator.count();
  if (count !== 1) throw new Error(`${what}: found ${count} on the page, expected 1`);
  return locator;
}

async function number(page, picture, marks) {
  for (const [index, [locator, side]] of marks.entries()) {
    await only(locator, `${picture}, number ${index + 1}`);
    await locator.evaluate((el, [n, where]) => {
      const SIZE = 24;
      const box = el.getBoundingClientRect();
      const middle = box.top + box.height / 2;
      let textWidth = 0;
      if (where === 'text') {
        const pen = document.createElement('canvas').getContext('2d');
        pen.font = getComputedStyle(el).font;
        textWidth = pen.measureText(el.value ?? el.textContent).width;
      }
      const [x, y] = {
        corner: [box.right - 30, box.top],
        left: [box.left - 18, middle],
        right: [box.right + 20, middle],
        text: [box.left + textWidth + 22, middle],
        under: [box.left + box.width / 2, middle + 32],
        inside: [box.right - 26, box.top + 26],
        end: [box.right - 26, middle],
      }[where];
      const mark = document.createElement('div');
      mark.className = 'manual-mark';
      mark.textContent = n;
      mark.style.cssText = `position:absolute;left:${x + window.scrollX - SIZE / 2}px;top:${y + window.scrollY - SIZE / 2}px;`
        + `width:${SIZE}px;height:${SIZE}px;border-radius:50%;background:#ffc928;color:#111;`
        + `font:700 13px/${SIZE}px Helvetica,Arial,sans-serif;text-align:center;box-shadow:0 0 0 3px #1c1c1c;z-index:99999`;
      document.body.append(mark);
    }, [index + 1, side]);
  }
}

/** Number the controls and save the part of the page from the top of one element to the bottom of another. */
async function picture(page, name, { from, to, marks }) {
  if (wanted.length && !wanted.includes(name)) return;
  await page.evaluate(() => document.activeElement?.blur());
  await page.mouse.move(0, 0);
  await page.waitForTimeout(400);
  await number(page, name, marks);
  const first = await (await only(from, `${name}, its top`)).boundingBox();
  const last = await (await only(to, `${name}, its bottom`)).boundingBox();
  const wide = await page.getByRole('tablist').boundingBox();
  const ROOM = 14;
  await page.screenshot({
    path: path.join(OUT, name), fullPage: true,
    clip: { x: wide.x - ROOM, y: first.y - ROOM, width: wide.width + 2 * ROOM, height: last.y + last.height - first.y + 2 * ROOM },
  });
  await page.evaluate(() => document.querySelectorAll('.manual-mark').forEach((mark) => mark.remove()));
  console.log(`images/manual/${name}`);
}

const server = await serve();
const browser = await chromium.launch({ channel: 'chrome' });
try {
  const page = await browser.newPage({ viewport: { width: 1000, height: 1400 }, deviceScaleFactor: 2, locale: 'en-US' });
  await page.clock.setFixedTime(NOW);
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  await page.getByRole('tab', { name: 'Standard' }).waitFor({ timeout: 180000 });

  // Every tab stays in the page, so a control is looked for among those that can be seen.
  const seen = (locator) => locator.filter({ visible: true });
  const card = (inside) => seen(page.locator('.MuiPaper-root').filter({ has: inside })).last();
  const field = (label) => seen(page.locator('.MuiTextField-root').filter({ has: page.getByText(label, { exact: true }) }));
  const button = (name) => seen(page.getByRole('button', { name, exact: true }));
  const dropArea = () => seen(page.locator('.MuiPaper-root').filter({ has: page.locator('input[type=file]') }));
  const choose = async (label, option) => {
    await field(label).getByRole('combobox').click();
    await page.getByRole('option', { name: option, exact: true }).click();
  };
  const fill = (label, text) => field(label).getByRole('textbox').fill(text);
  const tab = (name) => page.getByRole('tab', { name }).click();
  const finished = () => seen(page.getByText(/^Analysis complete/)).waitFor({ timeout: 180000 });

  // Standard: the settings, then the finished plot and its buttons.
  await fill('Plot Info (Title)', 'Example MM / 47k 150pF / TRS-1007');
  await choose('Test Record', 'TRS-1007');
  await choose('Recording Type', 'Without RIAA');
  await dropArea().locator('input').setInputFiles(recording('Example MM 47k 150pF TRS1007.wav'));
  await button('Analyze Audio').click();
  await finished();
  await page.waitForTimeout(1500);
  await picture(page, 'standard.png', {
    from: page.getByRole('tablist'), to: button('Analyze Audio'),
    marks: [
      [dropArea(), 'corner'], [field('Plot Info (Title)'), 'corner'], [field('Equipment Info'), 'corner'], [field('Test Record'), 'corner'],
      [field('Recording Type'), 'corner'], [field('Plot Style'), 'corner'], [field('Author'), 'corner'], [button('Analyze Audio'), 'end'],
    ],
  });
  await picture(page, 'standard-plot.png', {
    from: card(page.locator('.sjplot-plot')), to: button('Send to Explorer'),
    marks: [
      [button('Copy plot to clipboard'), 'left'], [button('Download plot as PNG'), 'under'],
      [button('Download Plot CSV'), 'left'], [button('Send to Explorer'), 'right'],
    ],
  });

  // Advanced: numbers only on what Standard does not have.
  await tab('Advanced');
  await dropArea().first().locator('input').setInputFiles(recording('Example MM 47k 150pF TRS1007.wav'));
  await choose('Test record (for record corrections)', 'TRS-1007');
  await choose('RIAA Mode', 'Bass Only');
  await page.waitForTimeout(500);
  await picture(page, 'advanced.png', {
    from: page.getByRole('tablist'), to: button('Analyze Audio'),
    marks: [
      [dropArea().nth(1), 'corner'], [field('Test record (for record corrections)'), 'corner'],
      [field('Normalize (Hz)'), 'corner'], [field('Start Frequency (Hz)'), 'corner'], [field('End Frequency (Hz)'), 'corner'],
      [field('Normalization Mode'), 'corner'], [field('RIAA Mode'), 'corner'], [field('RIAA Inverse'), 'corner'],
    ],
  });

  // The Explorer: files and curves, then the plot and what is done with it.
  await tab('Explorer');
  await choose('Test Record', 'STR 100');
  await choose('Recording Type', 'Without RIAA');
  await page.locator('input[type=file][multiple]').setInputFiles([100, 300].map((load) => recording(`Example MM 47k ${load}pF STR100.wav`)));
  await seen(page.getByText('All files', { exact: true })).waitFor();
  await finished();
  await page.waitForTimeout(2500);
  const firstFile = card(page.getByLabel('Move 100pF'));
  const allFiles = card(page.getByLabel('Unlink all files'));
  await picture(page, 'explorer-files.png', {
    from: page.getByRole('tablist'), to: allFiles,
    marks: [
      [field('Test Record'), 'corner'], [field('Recording Type'), 'corner'],
      [page.locator('div').filter({ has: page.locator('input[type=file][multiple]') }).last(), 'corner'],
      [page.getByLabel('Move 100pF'), 'under'], [firstFile.getByLabel('Name', { exact: true }), 'text'],
      [firstFile.getByText('Left', { exact: true }), 'right'], [firstFile.getByRole('group').first(), 'right'],
      [firstFile.getByLabel('Unlink', { exact: true }), 'left'], [allFiles.getByText('All files', { exact: true }), 'text'],
    ],
  });
  await picture(page, 'explorer-plot.png', {
    from: card(page.getByText('Octave Smoothing', { exact: true })), to: card(page.getByText('Downloads', { exact: true })),
    marks: [
      [field('Octave Smoothing'), 'corner'], [field('Normalization Mode'), 'corner'], [field('Normalize (Hz)'), 'corner'],
      [field('End Frequency (Hz)'), 'corner'], [page.locator('.js-plotly-plot .nsewdrag').first(), 'inside'],
      [field('Plot Info (Title)'), 'corner'], [button('Download CSV'), 'right'],
    ],
  });
} finally {
  await browser.close();
  server.close();
}
