import assert from 'node:assert/strict';
import {readFile, readdir} from 'node:fs/promises';
import {join} from 'node:path';
import test from 'node:test';

const root = new URL('./', import.meta.url);
// docs/ holds hash-bound review snapshots of earlier pages: records, not live copy.
const forbidden = /\b(?:retold|retell(?:ing|ings|s)?|re[- ]telling|plain[-\s]+language(?:[-\s]+version)?|telling depths?|source-grounded telling|beside a telling|English telling|1-, 5-, and 20-minute)\b/i;
// Historical editions and artwork provenance describe other authors' works,
// rather than the app's short readings. Keep these exact, bounded contexts.
const atlasHistory = [
  "A modern Arabic prose retelling of the poem's full narrative, catalogued by classicist Peter Pormann alongside Khalidi's earlier version — evidence that into the twenty-first century Arabic readers still met Odysseus chiefly in paraphrase rather than complete translation.",
  "Adaptation / retelling",
  "Airisa Chansiri's 352-page Thai Odyssey, published by Gypzy in March 2026, bears the subtitle ลำนำแห่งยูลิสซีส — 'The Lay of Ulysses' — and joins Thailand's recent trade retellings of Western epics.",
  "Chintha Publishers' Malayalam Odyssey by K. P. Balachandran is sold as a full-length prose rendering for readers who had often met Homer through retellings and English classroom texts; its exact extent remains unconfirmed.",
  "Egyptian man of letters Dreini Khashaba, chief of Taha Hussein's translation bureau, published the earliest documented Arabic Odyssey in 1945 — the whole tale in flowing prose for Cairo readers, a generation before Khalidi's better-known retelling.",
  "Lamb used Chapman's Odyssey as the narrative basis for his children's retelling.",
  "Narrative source for retelling",
  "Paraphrase / retelling",
  "Poet Simon Armitage recast the Odyssey as dramatic dialogue for a BBC-commissioned radio production broadcast on Radio 4 in 2004; Faber published the script as Homer's Odyssey in 2006 — a retelling for voices rather than a line-by-line translation.",
  "The Odyssey's first arrival in Arabic: pioneering Lebanese feminist Anbara Salam Khalidi retold the whole poem in clear prose from English versions, deliberately avoiding the ornate verse of al-Bustani's Iliad — accessibility for ordinary readers, not philology, was her aim."
];
const artworkHistory = [
  "Look along the bottom edge: this engraving is signed three times - Tibaldi invented it, Fratta drew it, Crivellari cut it - above Italian verses retelling the scene, so the 'unknown artist' is really a named team.",
  "Despite older labels crediting Flaxman, this is a tonal wood-engraving from James Baldwin's 'Thirty More Famous Stories Retold' (1905); its printed caption reads 'Ulysses makes himself known to Telemachus.'",
];

async function* sources(directory = '') {
  for (const entry of await readdir(new URL(directory || '.', root), {withFileTypes: true})) {
    if (entry.name.startsWith('.')) continue;
    const name = join(directory, entry.name);
    if (entry.isDirectory()) yield* sources(name + '/');
    else if (/\.(?:html|in|js|json|xml|txt|css|mjs|py)$/.test(entry.name)
      && !/\.test\.mjs$|(?:^|\/)test_[^/]+\.py$/.test(name)
      && !name.startsWith('docs/')) yield name;
  }
}

test('site pages, data, and mosaic template contain no app short-reading copy', async () => {
  const violations = [];
  for await (const name of sources()) {
    let source = await readFile(new URL(name, root), 'utf8');
    if (name === 'translations/index.html') {
      for (const context of atlasHistory) source = source.replaceAll(JSON.stringify(context), '""');
    }
    if (name === 'mosaic/index.html' || name === 'mosaic/build-inventory.json') {
      for (const context of artworkHistory) source = source.replaceAll(context, '');
    }
    const match = source.match(forbidden);
    if (match) violations.push(`${name}: ${source.slice(Math.max(0, match.index - 70), match.index + match[0].length + 100)}`);
  }
  assert.deepEqual(violations, []);
});
