// Explorer's comparison CSV with two curves whose first points sit at different frequencies: the page's code as it is today, and as changed.
import { readFileSync } from 'node:fs';
const old = await import('./work/comparison_today.js');
const changed = await import('./work/comparison_changed.js');
const curves = JSON.parse(readFileSync(new URL('./out/ends_use_curves.json', import.meta.url), 'utf8'));
for (const name of ['STR100.wav', 'TRS1007.wav']) {
  const shown = curves[name].map((c) => ({ label: c.label, set: { show: { response: true } }, curves: { response: c.response, crosstalk: { f: [], db: [] }, h2: { f: [], db: [] }, h3: { f: [], db: [] } } }));
  for (const [what, mod] of [['page today', old], ['page changed', changed]]) {
    const lines = mod.comparisonCsv(shown).trim().split('\r\n');
    console.log(`${name} L and R, ${what}: ${lines.length - 1} rows\n   ` + lines.slice(0, 5).join('\n   ') + '\n   ...\n   ' + lines.slice(-2).join('\n   '));
  }
}
