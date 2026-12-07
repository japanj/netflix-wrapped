// Renders the cards to ./previews/*.png in Node so you can eyeball the design without a browser.
import { createCanvas, GlobalFonts } from '@napi-rs/canvas';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { renderCards } from '../src/lib/cards.js';

for (const w of [500, 700, 800]) {
  GlobalFonts.registerFromPath(`node_modules/@fontsource/figtree/files/figtree-latin-${w}-normal.woff2`, 'Figtree');
}
const data = JSON.parse(readFileSync(process.argv[2] ?? 'scripts/sample.json', 'utf8'));
mkdirSync('previews', { recursive: true });
for (const c of renderCards(data, createCanvas)) {
  writeFileSync(`previews/${c.id}.png`, c.canvas.toBuffer('image/png'));
  console.log('wrote previews/' + c.id + '.png');
}
