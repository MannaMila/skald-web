# Mosaic build sources

This is the site-owned snapshot of the previously untracked marketing tooling, with the December licensed-image safeguards. `viewer_site_template.html.in` is the live viewer template. The original tooling directory was backed up before this copy was edited; no app checkout or shared marketing tooling was changed.

Run from the site root:

```sh
SKALD_MOSAIC_SOURCE_CHECKOUT=/Volumes/Dev/Code/skald-dec bash mosaic/rebuild-from-main.sh
/Volumes/Dev/Code/skald/.venv-ad-assets/bin/python -m unittest discover -s mosaic/tooling -p 'test_*.py'
node --test
node mosaic/verify-browser.mjs /Volumes/Dev/Code/skald-dec-cache/mosaic/shots
```

The rebuild creates an isolated temporary package, uses the app's shipped assets and the legacy package's read-only screenshot/cache inputs, validates the staged site, then replaces the local mosaic output. `SKALD_MOSAIC_DRY_RUN=1` keeps the site output unchanged. The script requires at least 15 GB free on `/Volumes/Dev` and the existing Pillow environment. Social cards also require ffmpeg/ffprobe. It never publishes.

Without `SKALD_MOSAIC_SOURCE_CHECKOUT`, the rebuild fetches app `origin/main` into a temporary detached worktree. **After the December app PR merges, rerun that default build before reviewing this draft for merge.**

The inventory retains stable baseline Odyssey IDs, adds referenced artworks, and deduplicates cross-listed assets in traversal order: Odyssey first, then the other Greek works in shelf/author/family order. A cross-listed photograph appears once in its first group. `build-inventory.json` records the source commit, shipped-asset checksums, placements and documentation. Every VMFA image must pass its exact agreement-ID, sidecar, checksum and documentation checks; other restricted images remain rejected.

Licensed photographs are contained without enlargement, decoration or text overlays on the wall and in the detail viewer’s resting state. Their full documentation appears beside the detail and on the permanent art page, with the six object records repeated on Credits. The owner's 2026-12-04 rulings enable the same detail zoom/pan, help overlays, native sharing, individual link-preview cards and generic wall card imagery as other artworks. Individual cards use the shared source-asset generator and layout. The headless browser check uses a fresh temporary Chrome profile and intercepts Google requests while testing the existing analytics bootstrap.
