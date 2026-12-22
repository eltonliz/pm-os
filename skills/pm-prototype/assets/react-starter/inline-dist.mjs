import fs from 'node:fs';
import path from 'node:path';

/**
 * Post-build hook that inlines Vite-generated JS/CSS assets into dist/index.html
 * so the prototype opens cleanly via file:// double-click with zero CORS errors.
 */
const distDir = path.resolve(process.cwd(), 'dist');
const htmlPath = path.join(distDir, 'index.html');

if (!fs.existsSync(htmlPath)) {
  process.exit(0);
}

let html = fs.readFileSync(htmlPath, 'utf-8');

function getAttr(attrs, name) {
  const re = new RegExp(`(?:^|\\s)${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)'|([^\\s/>]+))`, 'i');
  const m = re.exec(attrs);
  return m ? (m[1] ?? m[2] ?? m[3] ?? '') : '';
}

function escapeInlineScript(js) {
  return js.replace(/<\/(script)/gi, '<\\/$1');
}

function escapeInlineStyle(css) {
  return css.replace(/<\/(style)/gi, '<\\/$1');
}

html = html.replace(/<link\b([^>]*)>/gi, (match, attrs) => {
  const rel = getAttr(attrs, 'rel').toLowerCase().split(/\s+/);
  const href = getAttr(attrs, 'href');
  if (!href) return match;
  const assetPath = path.join(distDir, href.replace(/^\.\//, ''));
  if (!fs.existsSync(assetPath)) return match;
  if (rel.includes('stylesheet')) {
    const css = escapeInlineStyle(fs.readFileSync(assetPath, 'utf-8'));
    return `<style>\n${css}\n</style>`;
  }
  if (rel.includes('modulepreload') && href.toLowerCase().endsWith('.js')) {
    const js = escapeInlineScript(fs.readFileSync(assetPath, 'utf-8'));
    return `<script type="module" data-inlined-preload="${href}">\n${js}\n</script>`;
  }
  return match;
});

html = html.replace(/<script\b([^>]*)>\s*<\/script>/gi, (match, attrs) => {
  const src = getAttr(attrs, 'src');
  if (!src) return match;
  const cleanSrc = src.replace(/^\.\//, '');
  const assetPath = path.join(distDir, cleanSrc);
  if (!fs.existsSync(assetPath)) return match;
  const js = escapeInlineScript(fs.readFileSync(assetPath, 'utf-8'));
  const isModule = getAttr(attrs, 'type').toLowerCase() === 'module';
  if (isModule) {
    return `<script type="module">\n${js}\n</script>`;
  }
  return `<script>\n${js}\n</script>`;
});

fs.writeFileSync(htmlPath, html, 'utf-8');
console.log('[inline-dist] Packed single-file dist/index.html for offline file:// preview.');
