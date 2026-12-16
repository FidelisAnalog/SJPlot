/**
 * Write the manual as a page for the myhi.fi site: spa/dist/site/manual.md.
 *
 *     node tools/manual/site_page.mjs
 *
 * Run by .github/workflows/publish.yml. MANUAL.md is the only copy that is edited. The page is its
 * text with the site's settings in front, its pictures taken from where the site keeps them, and
 * its links to other files of this repository made into links to GitHub.
 *
 * The page has a link back to SJPlot, except when it was opened from SJPlot (?from=sjplot): there,
 * SJPlot is still open in its own tab with the user's work in it. The "from" is then taken off the
 * address, so that an address copied from the bar has the link for whoever follows it.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const OUT = resolve(root, 'spa/dist/site/manual.md');
const GITHUB = 'https://github.com/FidelisAnalog/SJPlot/blob/main/';
const PICTURES = 'images/manual/';
const SITE_PICTURES = '/assets/tools/sjplot/manual/';

const FRONT = `---
title: "SJPlot manual"
permalink: /tools/sjplot-manual
layout: minimal
nav_exclude: true
---

<style>
  /* The myhi.fi logo in place of the search box, sized as on the SJPlot page. */
  #main-header { padding: 0.5rem 2rem; }
  #main-header .search { display: none; }
  .manual-logo img { height: 2.25rem; width: auto; display: block; }
  .main-content img { display: block; margin: 1rem 0; }
</style>
<script>
  document.getElementById('main-header')?.insertAdjacentHTML('afterbegin',
    '<a class="manual-logo" href="/" aria-label="myhi.fi home"><img src="/images/myhifi_lockup_wht.svg" alt="myhi.fi"></a>');

  const address = new URL(window.location);
  const fromSJPlot = address.searchParams.get('from') === 'sjplot';
  if (fromSJPlot) {
    address.searchParams.delete('from');
    window.history.replaceState({}, '', address);
  }
</script>

<p id="back-to-sjplot"><a href="/tools/sjplot">← Back to SJPlot</a></p>
<script>if (fromSJPlot) document.getElementById('back-to-sjplot').remove();</script>

`;

const text = readFileSync(resolve(root, 'MANUAL.md'), 'utf8')
  .replace(/<!--[\s\S]*?-->\n*/, '') // the note on when it was last checked
  .replace(/\]\((?!https?:|#|\/)([^)#]+)(#[^)]*)?\)/g, (link, file, section = '') => {
    if (!existsSync(resolve(root, file))) throw new Error(`MANUAL.md links to ${file}, which is not there.`);
    return file.startsWith(PICTURES) ? `](${SITE_PICTURES}${file.slice(PICTURES.length)})` : `](${GITHUB}${file}${section})`;
  });
if (/\{\{|\{%/.test(text)) throw new Error('MANUAL.md holds {{ or {%, which the site would take as its own code.');

mkdirSync(dirname(OUT), { recursive: true });
writeFileSync(OUT, FRONT + text);
console.log('spa/dist/site/manual.md');
