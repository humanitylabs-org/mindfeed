'use strict';
// mindfeed#10: with the switch on, each rating button shows when the card can come back, from the server's gaps.
// Run: node --test tests/rating-intervals.test.cjs
const {test} = require('node:test'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const web = path.join(__dirname, '..', 'app', 'web');
const js = fs.readFileSync(path.join(web, 'app.js'), 'utf8');
const css = fs.readFileSync(path.join(web, 'styles.css'), 'utf8');
const src = js.match(/function gapText\(d\) \{[\s\S]*?\n {2}\}/);
const gapText = new Function(`${src[0]}; return gapText;`)();

test('interval wording: never, hours, days, months; no dates', () => {
  assert.equal(gapText(null), 'Never');
  assert.equal(gapText(undefined), 'Never');
  assert.equal(gapText(0.25), '6 h');
  assert.equal(gapText(1), '1 day');
  assert.equal(gapText(4), '4 days');
  assert.equal(gapText(12), '12 days');
  assert.equal(gapText(45), '45 days');
  assert.equal(gapText(90), '3 mo');
  assert.equal(gapText(45 * 3), '4.5 mo');
});

test('the page takes intervals from the server, never a hard-coded schedule', () => {
  assert.match(js, /F\.gaps\[b\.dataset\.rate\]/);
  assert.doesNotMatch(js, /\b(45|12)\s*days?\b/);
});

test('switch off: no interval line, icons stay; on: icons hidden', () => {
  assert.match(js, /if \(!on\) \{ g\?\.remove\(\)/);
  assert.match(css, /html\[data-intervals\] \.scale button i \{ display: none; \}/);
  assert.doesNotMatch(css.replace(/html\[data-intervals\][^{]*\{[^}]*\}/g, ''), /\.gap\b/, 'interval styles only apply with the switch on');
});
