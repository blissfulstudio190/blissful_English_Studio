# Treedays watercolor art release (quality first)

The growth engine, 30 species, exact points 0–99, seed-burial state, saved gardens,
pot/background, watering, diary visibility and feed remain the existing owners.
No database migration. The present runtime fix only removes non-uniform flower
and bud deformation, using the native face/profile. Do not move the user’s
growth point to a nearest keyframe. Do not use a separate translucent flower
on top of another flower.

## Masters and design review

The previous 30 × 25 watercolor contact-sheet images are **style references**
only: 120–250 px cells with a lavender background and some silhouette changes.
Do not upscale or chroma-key them and call them native 2048px originals.
Keep those references, existing atlas masters and approved new paintings
independently versioned; never overwrite existing `static/garden` assets.

The final botanical artist paints each canonical plant frame or retouches an
already painted component at its native proportions and precomposes the complete
plant at the canonical root. A frontal and natural profile flower can differ
anatomically, but do not use anisotropic scaling to simulate it. A partially
open flower is a distinct botanical drawing, not a horizontally flattened
open bloom. The static source coordinates and stage identities must match.
Review leaf veins, petals, pigment texture, natural hue, bud/fruit/seed identity,
dark-background halos, edge transparency, frame-to-frame continuity, actual
mobile/desktop enlargement, and individual stem/leaf movement. Source drawings
must have genuine native resolution; the automated gate cannot infer whether a
large PNG was upscaled. Keep art review and source hashes with each release.

## Asset contract

- Master folder and canonical reference folder each contain
  `species-00/000.png` through `species-29/099.png`.
- Masters are native square RGBA PNGs at least 2048px, reference PNGs at least
  256px, on the same square canvas with the original soil anchor. No background,
  ground or pot. The 90–99 mature collection poses remain distinct from the
  existing current-plant seed-burial view.
- Each root has `manifest.json` with `source_sha256` (SHA-256 of the same
  canonical garden-art.js) and an immutable lowercase `version`. After actual
  human review, the master manifest adds `manual_review: "approved"` and
  `native_master_review: "approved"`. Do not set those flags automatically.
- Preview checks can use the 25 existing representative points, but no release
  can be created from them. Release validates all 3000 point/species combinations.
- Review original geometry and generated artwork separately. Rejection for
  silhouette drift is intentional: fix the drawing rather than weaken the gate.

```sh
node scripts/treedays-watercolor/test-flower-geometry.cjs
node scripts/treedays-watercolor/test-frame-view.mjs
python scripts/treedays-watercolor/test_validate.py
python scripts/treedays-watercolor/validate.py --masters /path/masters --reference /path/reference --report /path/report.json
node scripts/treedays-watercolor/publish.mjs /path/masters /path/report.json /path/release-output
```

The release gate checks exact source version, full coverage, native image dimensions,
alpha and edge bounds, mask overlap / drift, interior transparency, review status,
and file hashes. Conversion builds separate 512px / 1024px WebPs with lossless alpha.
Compare the compressed assets to masters visually and check their measured load sizes.
Store large masters outside the Git repo, e.g. an authorized private object bucket.
Use separate immutable deployment paths so the old renderer can be instantly restored.
Do not publish to production until the complete release, storage and actual mobile
and desktop browser tests have passed, including night/day backgrounds, animations,
zoom, seed-burial state, diary privacy and user-data regression.

The optional independent frame view is **not wired into production** until the
approved release manifest exists and #834 has merged. It loads only the requested
and imminent frames, switches one fully decoded image without crossfade, rejects
stale loads, and respects reduced motion. Full growth and leaf/bud animation
continuity must be visually approved before it replaces the existing live renderer.
