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
  const re = new RegExp(`(?:^|\\s)${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)'|([^\\s>]+))`, 'i');
  const m = re.exec(attrs);
  return m ? (m[1] ?? m[2] ?? m[3] ?? '') : '';
}

html = html.replace(/<link\b([^>]*)>/gi, (match, attrs) => {
  const rel = getAttr(attrs, 'rel').toLowerCase().split(/\s+/);
  const href = getAttr(attrs, 'href');
  if (!href) return match;
  const assetPath = path.join(distDir, href.replace(/^\.\//, ''));
  if (!fs.existsSync(assetPath)) return match;
  if (rel.includes('stylesheet')) {
    const css = fs.readFileSync(assetPath, 'utf-8');
    return `<style>\n${css}\n</style>`;
  }
  if (rel.includes('modulepreload') && href.toLowerCase().endsWith('.js')) {
    const js = fs.readFileSync(assetPath, 'utf-8').replace(/<\/script>/gi, '<\\/script>');
    return `<script type="module">\n${js}\n</script>`;
  }
  return match;
});

html = html.replace(/<script\b([^>]*)src=["']([^"']+)["']([^>]*)><\/script>/gi, (match, pre, src, post) => {
  const cleanSrc = src.replace(/^\.\//, '');
  const assetPath = path.join(distDir, cleanSrc);
  if (!fs.existsSync(assetPath)) return match;
  const js = fs.readFileSync(assetPath, 'utf-8').replace(/<\/script>/gi, '<\\/script>');
  const isModule = /\btype=["']module["']/i.test(pre + post);
  if (isModule) {
    // Convert top-level ES bundle invocation safely into inline script or module
    return `<script type="module">\n${js}\n</script>`;
  }
  return `<script>\n${js}\n</script>`;
});

fs.writeFileSync(htmlPath, html, 'utf-8');
console.log('[inline-dist] Packed single-file dist/index.html for offline file:// preview.');
