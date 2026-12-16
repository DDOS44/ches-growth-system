// html2pdf.mjs: one HTML page -> one PDF with Playwright Chromium (installed by tools/setup_radar.py into radar/node_modules).
// Usage: node tools/html2pdf.mjs <input.html> <output.pdf>
// Needs a Chromium launch, so it must run with the sandbox disabled (the radar's launchd job is not sandboxed).
import { createRequire } from 'module';
import { pathToFileURL } from 'url';
import { join, dirname } from 'path';
import { fileURLToPath } from 'url';

const dir = process.env.RADAR_NODE_DIR || join(dirname(fileURLToPath(import.meta.url)), '..');
const require = createRequire(join(dir, 'package.json'));
const { chromium } = require('playwright');

const [input, output] = process.argv.slice(2);
if (!input || !output) { console.error('usage: node html2pdf.mjs <input.html> <output.pdf>'); process.exit(1); }

const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  await page.goto(pathToFileURL(input).href, { waitUntil: 'load' });
  try { await page.evaluate(() => document.fonts.ready); } catch {}
  await page.pdf({ path: output, format: 'A4', printBackground: true, preferCSSPageSize: true });
} finally {
  await browser.close();
}
