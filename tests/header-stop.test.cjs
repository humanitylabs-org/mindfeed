'use strict';
// mindfeed#12 (switch mindfeed:header-stop): in keep-going mode the Stop for now row goes and a top-left back button
// ends the run instead; off, the page is as before. Run: node --test tests/header-stop.test.cjs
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
function run({ card = true, continuing = false, reopen = null, on = false, crowded = false }) {
  const dom = { '#stop': el(), '#back': el(), '.top': el() };
  if (crowded) dom['.top'].scrollWidth = 400;
  const F = { switches: { 'header-stop': on } };
  new Function('$', 'current', 'F', 'continuing', 'reopen', `${src}; paintStop();`)(s => dom[s], () => (card ? {} : null), F, continuing, reopen);
  return { stop: !dom['#stop'].hidden, back: !dom['#back'].hidden, compact: dom['#back'].classList.contains('compact') };
}

test('switch off: the Stop for now row shows exactly as before and no back button', () => {
  assert.deepEqual(run({ continuing: true }), { stop: true, back: false, compact: false });
  assert.deepEqual(run({ continuing: false }), { stop: false, back: false, compact: false });
  assert.deepEqual(run({ continuing: true, reopen: 'x' }), { stop: false, back: false, compact: false });
});

test('switch on: keep-going shows the header back instead of the row; daily mode shows neither', () => {
  assert.deepEqual(run({ on: true, continuing: true }), { stop: false, back: true, compact: false });
  assert.deepEqual(run({ on: true, continuing: false }), { stop: false, back: false, compact: false });
  assert.deepEqual(run({ on: true, continuing: true, reopen: 'x' }), { stop: false, back: false, compact: false });
  assert.deepEqual(run({ on: true, continuing: true, card: false }), { stop: false, back: false, compact: false });
});

test('switch on, crowded header: chevron only, still named Stop for now', () => {
  assert.deepEqual(run({ on: true, continuing: true, crowded: true }), { stop: false, back: true, compact: true });
  assert.match(html, /<button type="button" class="back" id="back" aria-label="Stop for now" hidden>/);
  assert.ok(html.indexOf('id="back"') < html.indexOf('class="brand"'), 'back sits before the MindFeed name');
  assert.match(css, /\.back\.compact span \{ display: none; \}/);
});

test('the back button stops the run like the old row; the switch is off by default and linked', () => {
  assert.match(js, /e\.target\.closest\('#stop, #back'\)\) \{ stop\(\); return; \}/);
  assert.match(server, /'id': 'header-stop'[\s\S]*?'default': False, 'issues': \['humanitylabs-org\/mindfeed#12'\]/);
  assert.doesNotMatch(css.match(/\.back \{[^}]*\}/)[0], /#[0-9a-f]{3,6}\b/i, 'colours come from skin variables');
});
