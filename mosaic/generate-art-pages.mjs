import {socialImage} from "./social-image.mjs";
import { existsSync } from "node:fs";
import { mkdir, readFile, writeFile, rm } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const mosaicDir = path.dirname(fileURLToPath(import.meta.url));
const html = await readFile(path.join(mosaicDir, "index.html"), "utf8");
const dataMatch = html.match(/const data=(\{.*\});\nconst passages=/s);

if (!dataMatch) throw new Error("Could not read Mosaic artwork data");

const data = JSON.parse(dataMatch[1]);
const site = "https://skald.mannamila.com";
const makeSocial = process.argv.includes("--social");
const forceSocial = process.argv.includes("--force-social");
const existingRoutes = JSON.parse(
  (await readFile(path.join(mosaicDir, "art-routes.js"), "utf8"))
    .match(/globalThis\.MOSAIC_ART_ROUTES=(\{.*\});/)?.[1] || "{}",
);

function slugify(value) {
  return value
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/&/g, " and ")
    .replace(/[‘’']/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 86);
}

function artworkRoutes(artworks) {
  const bases = new Map();
  for (const artwork of artworks) {
    const base = slugify(artwork.title) || artwork.id;
    if (!bases.has(base)) bases.set(base, []);
    bases.get(base).push(artwork);
  }

  const routes = {};
  const used = new Set();
  for (const artwork of artworks) {
    if (existingRoutes[artwork.id]) {
      routes[artwork.id] = existingRoutes[artwork.id];
      used.add(routes[artwork.id]);
    }
  }
  for (const artwork of artworks) {
    if (routes[artwork.id]) continue;
    const base = slugify(artwork.title) || artwork.id;
    let route = base;
    if (bases.get(base).length > 1) {
      route = `${base}-${slugify(artwork.creator || artwork.museum || artwork.id)}`;
    }
    if (used.has(route)) route = `${route}-${slugify(artwork.id)}`;
    if (used.has(route)) throw new Error(`Duplicate artwork route: ${route}`);
    used.add(route);
    routes[artwork.id] = route;
  }
  return routes;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function descriptionFor(artwork) {
  if (artwork.licensed_documentation) return "The Greeks in Art · every picture in its place in the text.";
  const context = artwork.blurb || artwork.caption || `${artwork.title} by ${artwork.creator}.`;
  const book = artwork.work_id
    ? ` Explore its place in ${artwork.work_author}'s ${artwork.work_title}, ${artwork.family_title}, ${artwork.citation_unit === "line" ? "line" : ["herodotus", "thucydides"].includes(artwork.work_id) ? "chapter" : "section"} ${artwork.line_anchor}.`
    : artwork.book ? ` Explore its place in Book ${data.groups.find(({ book: id }) => id === artwork.book)?.roman} of the Odyssey.` : "";
  return `${context}${book}`.slice(0, 260);
}

function routePage(artwork, route) {
  const canonical = `${site}/mosaic/art/${route}/`;
  const licensed = artwork.licensed_documentation;
  const image = licensed ? `${site}/mosaic/assets/og.jpg` : `${site}/mosaic/social/${encodeURIComponent(artwork.id)}.jpg`;
  const documentation = licensed ? `<section class="licensed-documentation" aria-label="Photograph documentation">${['designation', 'title', 'date', 'medium', 'dimensions', 'collection_credit', 'photo_credit'].map(key => `<p>${escapeHtml(licensed[key])}</p>`).join('')}</section>` : '';
  const title = `${artwork.title} — ${artwork.creator} · ${artwork.work_id ? "The Greek Library" : "The Odyssey"} in Art`;
  const description = descriptionFor(artwork);
  const location = [artwork.museum || artwork.source_provider, artwork.city].filter(Boolean).join(" · ");
  const structured = {
    "@context": "https://schema.org",
    "@type": "VisualArtwork",
    name: artwork.title,
    creator: { "@type": "Person", name: artwork.creator },
    dateCreated: artwork.date || undefined,
    artform: artwork.medium || undefined,
    contentLocation: location || undefined,
    image: licensed ? undefined : image,
    url: canonical,
    description,
    sameAs: artwork.file_page_url || artwork.museum_url || undefined,
  };

  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${escapeHtml(title)}</title>
<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1">
<meta name="description" content="${escapeHtml(description)}">
<link rel="canonical" href="${canonical}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="Skald: The Greek Library">
<meta property="og:title" content="${escapeHtml(title)}">
<meta property="og:description" content="${escapeHtml(description)}">
<meta property="og:url" content="${canonical}">
<meta property="og:image" content="${image}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="${escapeHtml(`${artwork.title} by ${artwork.creator}`)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="${escapeHtml(title)}">
<meta name="twitter:description" content="${escapeHtml(description)}">
<meta name="twitter:image" content="${image}">
<meta name="twitter:image:alt" content="${escapeHtml(`${artwork.title} by ${artwork.creator}`)}">
<meta name="theme-color" content="#14100C">
<script type="application/ld+json">${JSON.stringify(structured).replace(/</g, "\\u003c")}</script>
<style>html{color-scheme:dark}body{margin:0;min-height:100vh;display:grid;place-items:center;background:#14100c;color:#f1e5cd;font:18px Georgia,serif}main{width:min(760px,calc(100% - 36px));text-align:center}img{display:block;max-width:100%;width:auto;height:auto;max-height:70vh;object-fit:contain;margin:auto;border:1px solid #5b4939}.licensed-documentation{white-space:pre-line}h1{font-size:clamp(30px,6vw,52px);margin:24px 0 8px}p{line-height:1.55;color:#e3d0ad}a{color:#c59a4a}</style>
</head>
<body>
<main>
 <img src="../../${licensed ? `assets/art/${artwork.id}.webp` : `social/${artwork.id}.jpg`}" width="${licensed ? artwork.asset_width : 1200}" height="${licensed ? artwork.asset_height : 630}" alt="${escapeHtml(`${artwork.title} by ${artwork.creator}`)}">
 <h1>${escapeHtml(artwork.title)}</h1>
 <p>${escapeHtml(artwork.creator)}${artwork.date ? ` · ${escapeHtml(artwork.date)}` : ""}${location ? ` · ${escapeHtml(location)}` : ""}</p>
${documentation}
 <p>${escapeHtml(description)}</p>
 <p><a href="../../?work=${encodeURIComponent(artwork.id)}">Open this artwork in the Mosaic</a></p>
</main>
${licensed ? '' : `<script>
const target=new URL('/mosaic/',location.origin);
for(const [key,value] of new URLSearchParams(location.search))target.searchParams.set(key,value);
target.searchParams.set('work','${artwork.id}');
location.replace(target);
</script>`}
</body>
</html>
`;
}


const routes = artworkRoutes(data.artworks);
const artDir = path.join(mosaicDir, "art");
const socialDir = path.join(mosaicDir, "social");
await mkdir(artDir, { recursive: true });
await mkdir(socialDir, { recursive: true });
await writeFile(
  path.join(mosaicDir, "art-routes.js"),
  `globalThis.MOSAIC_ART_ROUTES=${JSON.stringify(routes)};\n`,
);

for (const artwork of data.artworks) {
  const routeDir = path.join(artDir, routes[artwork.id]);
  await mkdir(routeDir, { recursive: true });
  await writeFile(path.join(routeDir, "index.html"), routePage(artwork, routes[artwork.id]));
  const output = path.join(socialDir, `${artwork.id}.jpg`);
  if (artwork.licensed_documentation) await rm(output, {force: true});
  else if (makeSocial && (forceSocial || !existsSync(output))) socialImage(artwork, output, mosaicDir);
}


const aliases = JSON.parse(await readFile(path.join(mosaicDir, 'art-aliases.json'), 'utf8'));
for (const {route, target} of Object.values(aliases)) {
  const artwork = data.artworks.find(art => art.id === target);
  if (!artwork || !routes[target]) throw new Error(`Missing retained artwork: ${target}`);
  const routeDir = path.join(artDir, route);
  await mkdir(routeDir, {recursive: true});
  await writeFile(path.join(routeDir, 'index.html'), routePage(artwork, routes[target]));
}

const sitemapUrls = [
  `${site}/mosaic/`,
  ...data.artworks.map((artwork) => `${site}/mosaic/art/${routes[artwork.id]}/`),
];
const sitemap = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${sitemapUrls.map((url) => ` <url><loc>${escapeHtml(url)}</loc></url>`).join("\n")}
</urlset>
`;
await writeFile(path.join(mosaicDir, "sitemap.xml"), sitemap);

console.log(
  `Generated ${data.artworks.length} artwork routes${makeSocial ? " and social previews" : ""}.`,
);

const creditsPath = path.join(mosaicDir, "attribution.html");
let credits = await readFile(creditsPath, "utf8");
credits = credits.replace(/\n      <!-- Licensed documentation -->[\s\S]*?<!-- End licensed documentation -->/g, '');
const objects = new Map();
for (const art of data.artworks) if (art.licensed_documentation) objects.set(art.licensed_documentation.collection_credit, art.licensed_documentation);
const records = [...objects.values()].map(doc => `<article class="credit-card"><h2>${escapeHtml(doc.title)}</h2><div style="white-space:pre-line">${['designation', 'title', 'date', 'medium', 'dimensions', 'collection_credit', 'photo_credit'].map(key => `<p>${escapeHtml(doc[key])}</p>`).join('')}</div></article>`).join('\n');
const section = `\n      <!-- Licensed documentation --><section class="credit-list" aria-label="Licensed photograph documentation">${records}</section><!-- End licensed documentation -->\n`;
credits = credits.replace('      <a class="attribution-back"', section + '      <a class="attribution-back"');
credits = credits.replace('Openly licensed photographs.', 'Photograph credits.').replace('Credits and open-license sources', 'Credits and sources');
await writeFile(creditsPath, credits);
