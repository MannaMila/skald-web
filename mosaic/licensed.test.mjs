import assert from 'node:assert/strict';
import {readFile, access} from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const html = await readFile(new URL('./index.html', import.meta.url), 'utf8');
const data = JSON.parse(html.match(/const data=(\{[\s\S]*?\});\nconst passages=/)[1]);
const licensed = data.artworks.filter(a => a.licensed_documentation);
const routes = JSON.parse((await readFile(new URL('./art-routes.js', import.meta.url), 'utf8')).match(/MOSAIC_ART_ROUTES=(.*);/)[1]);
const esc = s => s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');

test('eleven licensed photographs retain complete documentation and uncropped geometry', async () => {
  assert.equal(licensed.length, 11);
  assert.equal(licensed.filter(a => a.title.includes('(detail)')).length, 3);
  const attribution = await readFile(new URL('./attribution.html', import.meta.url), 'utf8');
  const objects = new Set();
  for (const artwork of licensed) {
    const doc = artwork.licensed_documentation;
    objects.add(doc.collection_credit);
    assert.ok(Math.abs((artwork.width / artwork.height) / (artwork.asset_width / artwork.asset_height) - 1) < .02);
    const page = await readFile(new URL(`./art/${routes[artwork.id]}/index.html`, import.meta.url), 'utf8');
    for (const field of ['designation', 'title', 'date', 'medium', 'dimensions', 'collection_credit', 'photo_credit']) {
      assert.ok(doc[field], `${artwork.id}: ${field}`);
      assert.ok(page.includes(esc(doc[field])), `${artwork.id}: page ${field}`);
      assert.ok(attribution.includes(esc(doc[field])), `${artwork.id}: credits ${field}`);
    }
    assert.ok(page.includes(`../../assets/art/${artwork.id}.webp`));
    assert.doesNotMatch(page, /location\.replace|object-fit:cover|border-radius/);
    for (const metadata of page.matchAll(/<(?:title|meta)[^>]*[^]*?(?:<\/title>|>)/g)) {
      assert.doesNotMatch(metadata[0], /Virginia Museum|VMFA/i);
    }
    await access(new URL(`./social/${artwork.id}.jpg`, import.meta.url));
    const card = `https://skald.mannamila.com/mosaic/social/${artwork.id}.jpg`;
    assert.ok(page.includes(`<meta property="og:image" content="${card}">`));
    assert.ok(page.includes(`<meta name="twitter:image" content="${card}">`));
    const structured = JSON.parse(page.match(/<script type="application\/ld\+json">(.*?)<\/script>/)[1]);
    assert.equal(structured.image, card);
    const tile = data.tiles.find(t => t.level === 3 && t.path === `assets/art/${artwork.id}.webp`);
    assert.ok(tile);
    assert.deepEqual([tile.x, tile.y, tile.width, tile.height], [artwork.x, artwork.y, artwork.width, artwork.height]);
  }
  assert.equal(objects.size, 6);
});

test('licensed modal retains documentation, normal zoom/pan/share controls, and a clear fitted photograph', () => {
  assert.match(html, /function licensedDocumentation\(w\)/);
  assert.match(html, /\$\{licensedDocumentation\(w\)\}/);
  assert.doesNotMatch(html, /#art-pane\.licensed[^}]*display:none/);
  assert.doesNotMatch(html, /detailView\.artwork\.licensed_documentation/);
  assert.match(html, /#art-pane\.licensed\{padding-bottom:84px\}/);
  assert.match(html, /^   <button type="button" data-share>Share this artwork<\/button>$/m);
  assert.doesNotMatch(html, /licensed_documentation\?[^\n]*data-share/);
  assert.match(html, /artPane\.classList\.toggle\('licensed',!!w\.licensed_documentation\)/);
  assert.doesNotMatch(html, /w\.licensed_documentation\?BASE_META\./);
  assert.doesNotMatch(html, /if\(w\.licensed_documentation\)return BASE_META/);
  assert.match(html, /const image=`\$\{location.origin\}\/mosaic\/social\/\$\{encodeURIComponent\(w.id\)\}.jpg`/);
  const start = html.indexOf('function licensedDocumentation(w)');
  const end = html.indexOf('\nfunction ', start + 1);
  const context = {esc};
  vm.createContext(context);
  vm.runInContext(html.slice(start, end), context);
  for (const art of licensed) {
    const rendered = context.licensedDocumentation(art);
    for (const value of Object.values(art.licensed_documentation)) assert.ok(rendered.includes(esc(value)));
  }
});
