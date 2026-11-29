import katex from 'katex';

// Records contain TeX fragments, without surrounding dollar delimiters. Keep
// alignment markup inside a display environment without rewriting the record.
export function renderMath(tex, display = false) {
  if (typeof tex !== 'string' || !tex.trim()) return null;
  const aligned = display && /(^|[^\\])&|\\\\/.test(tex) && !/^\s*\\begin\s*\{/.test(tex);
  const expression = aligned ? `\\begin{aligned}${tex}\\end{aligned}` : tex;
  try {
    return katex.renderToString(expression, {
      displayMode: display,
      output: 'htmlAndMathml',
      throwOnError: true,
      strict: 'error',
      trust: false,
      maxSize: 20,
      maxExpand: 1000,
      // Never share author-defined macros between records.
      macros: {},
    });
  } catch {
    // The caller renders original text through React, never an HTML error string.
    return null;
  }
}
