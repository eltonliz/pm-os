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

html = html.replace(/<link[^>]+rel=["']stylesheet["'][^>]*href=["']([^"']+)["'][^>]*>/gi, (match, href) => {
  const cleanHref = href.replace(/^\.\//, '');
  const assetPath = path.join(distDir, cleanHref);
  if (!fs.existsSync(assetPath)) return match;
  const css = fs.readFileSync(assetPath, 'utf-8');
  return `<style>\n${css}\n</style>`;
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
