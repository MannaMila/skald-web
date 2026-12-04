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
    assert.doesNotMatch(page, /\/social\/|location\.replace|object-fit:cover|border-radius/);
    for (const metadata of page.matchAll(/<(?:title|meta)[^>]*[^]*?(?:<\/title>|>)/g)) {
      assert.doesNotMatch(metadata[0], /Virginia Museum|VMFA/i);
    }
    await assert.rejects(access(new URL(`./social/${artwork.id}.jpg`, import.meta.url)));
    const tile = data.tiles.find(t => t.level === 3 && t.path === `assets/art/${artwork.id}.webp`);
    assert.ok(tile);
    assert.deepEqual([tile.x, tile.y, tile.width, tile.height], [artwork.x, artwork.y, artwork.width, artwork.height]);
  }
  assert.equal(objects.size, 6);
});

test('licensed modal documents the image, hides overlays, and holds the whole photograph in view', () => {
  assert.match(html, /function licensedDocumentation\(w\)/);
  assert.match(html, /\$\{licensedDocumentation\(w\)\}/);
  assert.match(html, /#art-pane\.licensed #art-help,#art-pane\.licensed #art-zoom\{display:none\}/);
  assert.match(html, /if\(!detailView\|\|detailView\.artwork\.licensed_documentation\)return/);
  assert.match(html, /artPane\.classList\.toggle\('licensed',!!w\.licensed_documentation\)/);
  assert.match(html, /w\.licensed_documentation\?BASE_META\.image/);
  assert.match(html, /w\.licensed_documentation\?BASE_META\.description/);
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
