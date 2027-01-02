"""Offline artwork quality gate. Does not change a pixel or publish any asset.

The original, plant-only reference and the new painted master must share a
square canvas and the exact same soil anchor. Each is independently reviewed.
Release requires all 100 source growth points for all 30 species; 90–99 remain
the legacy seed-burial / collection semantics at runtime.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

SPECIES = tuple(range(30))
POINTS = tuple(range(100))
PREVIEW_POINTS = (0, 1, 3, 5, 8, 12, 15, 19, 23, 27, 31, 35, 39, 43,
                  47, 51, 55, 59, 63, 67, 71, 75, 80, 85, 89)
MASK_SIZE = 512
MIN_MASTER = 2048


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_alpha(path, *, master, native=False):
    with Image.open(path) as im:
        if im.format != "PNG" or im.mode != "RGBA":
            raise ValueError("expected an RGBA PNG, not a baked background")
        w, h = im.size
        if w != h or (master and w < MIN_MASTER):
            raise ValueError(f"not a square native master of at least {MIN_MASTER}px: {w}x{h}")
        if not master and w < 256:
            raise ValueError("reference resolution too small")
        alpha = im.getchannel("A")
        if not alpha.getbbox():
            raise ValueError("empty drawing")
        # Real exterior transparent pixels must surround the entire canvas.
        if any(alpha.crop(box).getbbox() for box in
               ((0, 0, w, 1), (0, h-1, w, h), (0, 0, 1, h), (w-1, 0, w, h))):
            raise ValueError("drawing or nontransparent background touches a canvas edge")
        return alpha if native else alpha.resize((MASK_SIZE, MASK_SIZE), Image.Resampling.LANCZOS)


def pixels(mask):
    return mask.histogram()[255]


def compare_frame(master, reference):
    native_alpha = read_alpha(master, master=True, native=True)
    a = native_alpha.resize((MASK_SIZE, MASK_SIZE), Image.Resampling.LANCZOS)
    r = read_alpha(reference, master=False)
    am = a.point(lambda n: 255 if n >= 128 else 0)
    rm = r.point(lambda n: 255 if n >= 128 else 0)
    if not am.getbbox() or not rm.getbbox():
        raise ValueError("empty opaque silhouette")
    intersection = pixels(ImageChops.multiply(am, rm))
    union = pixels(ImageChops.lighter(am, rm))
    iou = intersection / union
    # A few soft outline pixels are allowed, but neither plant size nor root
    # position may drift between the old frame and the repaint.
    drift = max(abs(x-y) for x, y in zip(am.getbbox(), rm.getbbox())) / MASK_SIZE
    if iou < .90 or drift > .015:
        raise ValueError(f"silhouette/anchor mismatch: IoU={iou:.3f}, canvas drift={drift:.3f}")
    # Erode away antialiased edges. Tiny stems can have zero eroded area;
    # their coverage is already checked by the silhouette comparison.
    interior = am.filter(ImageFilter.MinFilter(5))
    # LANCZOS has negative lobes: a completely opaque narrow stem can
    # have a 247–249 alpha value after resizing, even though every source
    # pixel is 255. Measure native pixels within the exact same eroded
    # review-scale mask instead. This also catches subpixel transparent
    # holes that averaging at 512px would hide.
    interior = interior.resize(native_alpha.size, Image.Resampling.NEAREST)
    translucent = native_alpha.point(lambda n: 255 if n < 250 else 0)
    holes = pixels(ImageChops.multiply(interior, translucent))
    ratio = holes / max(1, pixels(interior))
    if ratio > .005:
        raise ValueError(f"interior translucency {ratio:.2%} (maximum 0.5%)")
    return {"iou": round(iou, 5), "drift": round(drift, 5), "translucency": round(ratio, 5)}


def run(master_root, reference_root, source, preview):
    meta = json.loads((master_root / "manifest.json").read_text())
    refmeta = json.loads((reference_root / "manifest.json").read_text())
    revision = sha256(source)
    if meta.get("source_sha256") != revision or refmeta.get("source_sha256") != revision:
        raise ValueError("source geometry version mismatch")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", str(meta.get("version", ""))):
        raise ValueError("invalid immutable art version")
    # A declared review is an explicit human step, not an automatically inferred
    # claim about genuine native resolution or brushwork quality.
    if not preview and (meta.get("manual_review") != "approved" or
                        meta.get("native_master_review") != "approved"):
        raise ValueError("native-resolution and visual review approvals required")
    points = PREVIEW_POINTS if preview else POINTS
    report = {"version": meta["version"], "source_sha256": revision, "preview": preview,
              "expected": len(SPECIES)*len(points), "passed": 0, "failures": [], "frames": []}
    for i in SPECIES:
        for n in points:
            rel = f"species-{i:02d}/{n:03d}.png"
            try:
                m = master_root / rel
                ref = reference_root / rel
                stats = compare_frame(m, ref)
                report["frames"].append({"species": i, "point": n, "master_sha256": sha256(m), **stats})
                report["passed"] += 1
            except (OSError, ValueError) as exc:
                report["failures"].append({"frame": rel, "error": str(exc)})
    report["release_eligible"] = not preview and not report["failures"] and report["passed"] == report["expected"]
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--masters", type=Path, required=True)
    ap.add_argument("--reference", type=Path, required=True)
    ap.add_argument("--source", type=Path, default=Path("frontend/js/garden-art.js"))
    ap.add_argument("--report", type=Path, required=True)
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args()
    try:
        result = run(args.masters, args.reference, args.source, args.preview)
    except (OSError, ValueError, KeyError) as exc:
        result = {"release_eligible": False, "failures": [{"error": str(exc)}]}
    args.report.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Validated {result.get('passed', 0)}/{result.get('expected', 0)}; "
          f"release_eligible={result['release_eligible']}, failures={len(result['failures'])}")
    raise SystemExit(1 if result["failures"] else 0)


if __name__ == "__main__":
    main()
