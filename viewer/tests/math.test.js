import test from 'node:test';
import assert from 'node:assert/strict';
import { renderMath } from '../src/math.js';

test('equations and inline symbols include accessible MathML', () => {
  const inline = renderMath(String.raw`P_{\rm base}`);
  assert.match(inline, /class="katex"/);
  assert.match(inline, /<math /);
  assert.match(inline, /<annotation encoding="application\/x-tex">/);
  assert.doesNotMatch(inline, /class="katex-display"/);
  const display = renderMath(String.raw`\rho=\frac{P}{RT\sum_i u_i}`, true);
  assert.match(display, /class="katex-display"/);
  assert.match(display, /<mfrac>/);
});

test('bare aligned rows render without changing source or nesting existing environments', () => {
  const tex = String.raw`a &= b + c \\ d &= \frac{e}{f}`;
  assert.match(renderMath(tex, true), /<mtable/);
  assert.equal(tex, String.raw`a &= b + c \\ d &= \frac{e}{f}`);
  const environment = String.raw`\begin{aligned}a &= b \\ c &= d\end{aligned}`;
  assert.match(renderMath(environment, true), /<mtable/);
  assert.equal(renderMath(String.raw`a & b`), null);
});

test('invalid TeX and recursive macros request a raw text fallback', () => {
  assert.equal(renderMath(String.raw`\frac{1}{`), null);
  assert.equal(renderMath(String.raw`\notARealMathCommand{x}`), null);
  assert.equal(renderMath(String.raw`\def\loop{\loop}\loop`), null);
  assert.equal(renderMath(''), null);
  assert.equal(renderMath(null), null);
});

test('untrusted TeX cannot load images, create links or inject author HTML', () => {
  for (const tex of [
    String.raw`\includegraphics{https://example.org/tracker.png}`,
    String.raw`\href{javascript:alert(1)}{click}`,
    String.raw`\htmlStyle{background:url(https://example.org/tracker)}{x}`,
    String.raw`\htmlClass{author-injected}{x}`,
  ]) {
    const html = renderMath(tex, true) ?? '';
    assert.doesNotMatch(html, /<(?:a|img|script)\b/);
    assert.doesNotMatch(html, /class="author-injected"|style="[^"]*background/);
  }
  const html = renderMath(String.raw`\text{<script>alert(1)</script>}`);
  assert.doesNotMatch(html, /<script>/);
  assert.match(html, /&lt;/);
});

test('macros defined in one record never affect another record', () => {
  assert.ok(renderMath(String.raw`\gdef\privateMacro{P}\privateMacro`));
  assert.equal(renderMath(String.raw`\privateMacro`), null);
});
