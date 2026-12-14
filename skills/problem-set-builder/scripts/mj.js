// 批量把 LaTeX 渲染成 SVG（stdin: JSON [{tex, display}] -> stdout: JSON [svg])
const { mathjax } = require('mathjax-full/js/mathjax.js');
const { TeX } = require('mathjax-full/js/input/tex.js');
const { SVG } = require('mathjax-full/js/output/svg.js');
const { liteAdaptor } = require('mathjax-full/js/adaptors/liteAdaptor.js');
const { RegisterHTMLHandler } = require('mathjax-full/js/handlers/html.js');
const { AllPackages } = require('mathjax-full/js/input/tex/AllPackages.js');

const adaptor = liteAdaptor();
RegisterHTMLHandler(adaptor);
const doc = mathjax.document('', {
  InputJax: new TeX({ packages: AllPackages, macros: {} }),
  OutputJax: new SVG({ fontCache: 'local' })
});

let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (c) => { raw += c; });
process.stdin.on('end', () => {
  let items = [];
  try { items = JSON.parse(raw); } catch (e) { console.error('BAD_INPUT'); process.exit(1); }
  const out = items.map((it) => {
    try {
      const node = doc.convert(it.tex, { display: !!it.display, em: 16, ex: 8, containerWidth: 1200 });
      return adaptor.outerHTML(node);
    } catch (e) {
      return '<span class="mathfail">[ERROR]</span>';
    }
  });
  process.stdout.write(JSON.stringify(out));
});
