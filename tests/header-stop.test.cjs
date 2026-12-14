'use strict';
// mindfeed#12 is now switch-default: in keep-going mode the Stop for now row is gone and a top-left back button ends
// the run instead, the only behaviour, for everyone, always on. Run: node --test tests/header-stop.test.cjs
const {test} = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const web = path.join(__dirname, '..', 'app', 'web');
const js = fs.readFileSync(path.join(web, 'app.js'), 'utf8');
const html = fs.readFileSync(path.join(web, 'index.html'), 'utf8');
const css = fs.readFileSync(path.join(web, 'styles.css'), 'utf8');
const server = fs.readFileSync(path.join(__dirname, '..', 'app', 'server.py'), 'utf8');
const src = js.match(/function paintStop\(\) \{[\s\S]*?\n {2}\}/)[0];

function el() {
  const cls = new Set();
  return { hidden: false, scrollWidth: 300, clientWidth: 360,
    classList: { add: c => cls.add(c), remove: c => cls.delete(c), contains: c => cls.has(c),
      toggle: (c, on) => (on ? cls.add(c) : cls.delete(c)) } };
}
function run({ card = true, continuing = false, reopen = null, crowded = false }) {
  const dom = { '#back': el(), '.top': el() };
  if (crowded) dom['.top'].scrollWidth = 400;
  new Function('$', 'current', 'F', 'continuing', 'reopen', `${src}; paintStop();`)(s => dom[s], () => (card ? {} : null), {}, continuing, reopen);
  return { back: !dom['#back'].hidden, compact: dom['#back'].classList.contains('compact') };
}

test('no switch to flip: the Stop for now row is gone from the markup', () => {
  assert.doesNotMatch(html, /id="stop"/);
  assert.doesNotMatch(css, /#stop\b/);
  assert.doesNotMatch(js, /#stop/);
});

test('daily mode shows no back control; keep-going shows it, reopen and no-card do not', () => {
  assert.deepEqual(run({ continuing: false }), { back: false, compact: false });
  assert.deepEqual(run({ continuing: true }), { back: true, compact: false });
  assert.deepEqual(run({ continuing: true, reopen: 'x' }), { back: false, compact: false });
  assert.deepEqual(run({ continuing: true, card: false }), { back: false, compact: false });
});

test('crowded header: chevron only, still named Stop for now', () => {
  assert.deepEqual(run({ continuing: true, crowded: true }), { back: true, compact: true });
  assert.match(html, /<button type="button" class="back" id="back" aria-label="Stop for now" hidden>/);
  assert.ok(html.indexOf('id="back"') < html.indexOf('class="brand"'), 'back sits before the MindFeed name');
  assert.match(css, /\.back\.compact span \{ display: none; \}/);
});

test('the back button stops the run; no switch is left in server.py', () => {
  assert.match(js, /e\.target\.closest\('#back'\)\) \{ stop\(\); return; \}/);
  assert.doesNotMatch(server, /header-stop/);
  assert.doesNotMatch(css.match(/\.back \{[^}]*\}/)[0], /#[0-9a-f]{3,6}\b/i, 'colours come from skin variables');
});
