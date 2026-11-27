"""Portable original-PNG lamp scene workflow. No image-model or network calls."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def resolve(base, value):
    path = Path(value)
    return (path if path.is_absolute() else Path(base) / path).resolve()


def digest(path):
    with Path(path).open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def target(root, value, protected=()):
    root = Path(root).resolve()
    path = resolve(root, value)
    if not path.is_relative_to(root) or path == root:
        raise ValueError(f"Output escapes the selected output root: {path}")
    if path.suffix.lower() not in (".jpg", ".jpeg"):
        raise ValueError("Scene outputs must be JPG")
    if path in {Path(p).resolve() for p in protected}:
        raise ValueError("An input image cannot be overwritten")
    return path


def require_available(paths, replace=False):
    if len(set(paths)) != len(paths):
        raise ValueError("Duplicate output paths")
    for path in paths:
        if path.exists() and not replace:
            raise FileExistsError(f"Existing output requires explicit --replace: {path}")


def save_jpg(image, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(path, quality=95, subsampling=0)
    with Image.open(path) as check:
        check.load()
        if check.format != "JPEG" or check.size != image.size:
            raise ValueError(f"JPG verification failed: {path}")


def require_size(size):
    if len(size) != 2 or any(type(v) is not int or v <= 0 for v in size):
        raise ValueError("size requires two positive integer pixel dimensions")
    return tuple(size)


def export_scene(source, output, size, root, replace=False, crop=None):
    size = require_size(size)
    source = Path(source).resolve()
    output = target(root, output, [source])
    require_available([output], replace)
    with Image.open(source) as image:
        if "A" in image.getbands() and image.getchannel("A").getextrema()[0] < 255:
            raise ValueError("Transparent products/masks are not opaque scenes")
        box = None
        if crop is not None:
            l, t, r, b = crop
            if not (0 <= l < r <= image.width and 0 <= t < b <= image.height):
                raise ValueError("Explicit crop lies outside the source")
            if abs(((r-l)/(b-t))/(size[0]/size[1])-1) > 0.001:
                raise ValueError("Explicit crop must already match the target aspect")
            box = tuple(crop)
        elif abs((image.width/image.height)/(size[0]/size[1])-1) > 0.001:
            raise ValueError("Aspect mismatch: recompose the background; no automatic crop")
        result = image.convert("RGB").resize(size, Image.Resampling.LANCZOS, box=box)
        save_jpg(result, output)
    return {"output": str(output), "size": size, "crop": box,
            "full_frame_retained": box is None, "quality": 95, "subsampling": 0}


def body_box(value, size):
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError("Provide the inspected source product_bbox [left,top,right,bottom]")
    l, t, r, b = value
    if not (0 <= l < r <= size[0] and 0 <= t < b <= size[1]):
        raise ValueError("Product bbox is outside its own source canvas")
    return tuple(value)


def projection(image, size, bbox, width, top, center, resample=Image.Resampling.LANCZOS):
    if not np.isfinite([width, top, center]).all() or width <= 0:
        raise ValueError("Invalid product placement")
    l, t, r, b = bbox
    scale = width / (r-l)
    tx, ty = center - (l+r)*0.5*scale, top - t*scale
    dims = (max(1, round(image.width*scale)), max(1, round(image.height*scale)))
    pos = (round(tx), round(ty))
    layer = Image.new(image.mode, size)
    scaled = image.resize(dims, resample)
    if image.mode == "RGBA":
        layer.alpha_composite(scaled, pos)
    else:
        layer.paste(scaled, pos)
    return layer, scale, (tx, ty)


def ceiling_mask(size, polyline):
    w, h = size
    points = np.asarray(polyline, dtype=float)
    if points.ndim != 2 or points.shape[1] != 2 or len(points) < 2:
        raise ValueError("ceiling_polyline needs ordered [x,y] pairs")
    if not np.isfinite(points).all() or points[0, 0] != 0 or points[-1, 0] != w:
        raise ValueError("Ceiling line must cover x=0 through canvas width")
    if np.any(np.diff(points[:, 0]) <= 0) or np.any(points[:, 1] < 0) or np.any(points[:, 1] > h):
        raise ValueError("Invalid ceiling geometry")
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).polygon([(0, 0), (w, 0)] + [tuple(p) for p in points[::-1]], fill=255)
    return mask, points


def contour_qc(alpha, ceiling, points, minimum):
    aa = np.asarray(alpha)
    opaque = aa >= 128
    ys, xs = np.nonzero(opaque)
    if not len(xs):
        raise ValueError("Product protection mask has no visible pixels")
    outside = int((opaque & (np.asarray(ceiling) == 0)).sum())
    gaps = []
    for x in np.unique(xs):
        last = np.flatnonzero(opaque[:, x])[-1]
        gaps.append(float(np.interp(x, points[:, 0], points[:, 1]) - last))
    gap = min(gaps)
    if outside or gap < minimum:
        raise ValueError(f"Ceiling clearance failed: outside={outside}, minimum={gap:.2f}px")
    return {"opaque_pixels_outside_ceiling": outside,
            "minimum_vertical_contour_clearance_px": gap,
            "visual_review_required": True}


def filled_silhouette(mask):
    raw = np.asarray(mask) >= 128
    hull = np.zeros(raw.shape, dtype=np.uint8)
    for y, row in enumerate(raw):
        xs = np.flatnonzero(row)
        if len(xs):
            hull[y, xs[0]:xs[-1]+1] = 255
    return Image.fromarray(hull)


def load_mask(path, size):
    with Image.open(path) as image:
        mask = image.getchannel("A") if "A" in image.getbands() else image.convert("L")
        if mask.size != size:
            raise ValueError("Protection/exclusion mask must match its own source canvas")
        return mask.copy()


def light_residual(background, ceiling, product, protection, config, base, job):
    photo_path = resolve(base, config["photo"])
    recipe = read_json(resolve(base, config["recipe"]))
    photo = Image.open(photo_path).convert("RGBA")
    if list(photo.size) != recipe["source_size"]:
        raise ValueError("Light recipe and photo source sizes differ")
    box = body_box(config.get("body_bbox", recipe["body_bbox"]), photo.size)
    if config.get("exclusion_mask"):
        mask = load_mask(resolve(base, config["exclusion_mask"]), photo.size)
    elif photo.size == product.size and box == tuple(job["_product_bbox"]):
        mask = protection
    else:
        raise ValueError("Different light/product canvases require a separate light exclusion_mask")
    hull = filled_silhouette(mask)
    w, h = background.size
    width, top, center = job["body_width"], job["body_top"], job.get("center_x", w/2)
    l, t, r, b = box
    sw, sh = photo.size
    scale = width / (r-l)
    tx, ty = center-(l+r)*0.5*scale, top-t*scale
    yy, xx = np.mgrid[:h, :w]
    sx, sy = (xx-tx)/scale, (yy-ty)/scale
    nx, ny = sx/sw-0.5, sy/sh-0.5
    terms = np.stack([np.ones_like(nx), nx, ny, nx*nx, nx*ny, ny*ny], axis=-1)
    coef = np.asarray(recipe["base_coefficients"], dtype=float)
    if coef.shape != (6, 3) or not np.isfinite(coef).all():
        raise ValueError("Invalid quadratic light recipe")
    smooth = photo.convert("RGB").filter(ImageFilter.GaussianBlur(config.get("blur_source_px", 5)))
    affine = (1/scale, 0, -tx/scale, 0, 1/scale, -ty/scale)
    mapped = np.asarray(smooth.transform((w, h), Image.Transform.AFFINE, affine,
                                       Image.Resampling.BICUBIC), dtype=float)
    delta = mapped - terms @ coef
    rx, ry = config.get("support_radii", [0.75, 0.33])
    if rx <= 0 or ry <= 0:
        raise ValueError("Light support radii must be positive")
    radius = np.sqrt(((sx-(l+r)/2)/((r-l)*rx))**2 + ((sy-t)/((r-l)*ry))**2)
    u = np.clip((radius-0.45)/0.55, 0, 1)
    fade = 1-u*u*(3-2*u)
    fade *= (sx >= 0) & (sx < sw) & (sy >= 0) & (sy < sh)
    projected, _, _ = projection(hull, (w, h), box, width, top, center, Image.Resampling.NEAREST)
    projected = projected.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.45))
    fade *= 1-np.asarray(projected, dtype=float)/255
    fade *= np.asarray(ceiling, dtype=float)/255
    return Image.fromarray(np.uint8(np.rint(np.clip(np.asarray(background, dtype=float)
                                                  + delta*fade[:, :, None], 0, 255))))


def render_job(spec, job, base):
    size = require_size(job["size"])
    background_path = resolve(base, job["background"])
    with Image.open(background_path) as source:
        if source.size != size:
            raise ValueError("Background must already have the exact delivery size")
        background = source.convert("RGB")
    if not job.get("composite", True):
        return background, background, {"product_composited": False, "visual_review_required": True}
    product_path = resolve(base, spec["product"])
    with Image.open(product_path) as source:
        if "A" not in source.getbands() or source.getchannel("A").getextrema()[0] == 255:
            raise ValueError("Use an original transparent product PNG; no automatic white removal")
        product = source.convert("RGBA")
    box = body_box(job.get("product_bbox", spec["product_bbox"]), product.size)
    protection = (load_mask(resolve(base, spec["product_mask"]), product.size)
                  if spec.get("product_mask") else product.getchannel("A"))
    width, top, center = job["body_width"], job["body_top"], job.get("center_x", size[0]/2)
    height = (box[3]-box[1])*width/(box[2]-box[0])
    if not (center-width/2 > 0 and center+width/2 < size[0] and top > 0 and top+height < size[1]):
        raise ValueError("The complete product body must retain canvas margins")
    mask, _, _ = projection(protection, size, box, width, top, center)
    ceiling, points = ceiling_mask(size, job["ceiling_polyline"])
    qc = contour_qc(mask, ceiling, points, job["minimum_clearance"])
    lit = background
    if spec.get("light"):
        workjob = dict(job, _product_bbox=box)
        lit = light_residual(background, ceiling, product, protection, spec["light"], base, workjob)
    layer, scale, translation = projection(product, size, box, width, top, center)
    final = lit.convert("RGBA")
    final.alpha_composite(layer)
    qc.update(product_composited=True, original_product_sha256=digest(product_path),
              uniform_scale=scale, translation=list(translation), body_width=width,
              body_top=top, center_x=center, source_product=str(product_path))
    return final.convert("RGB"), lit, qc


def compose_manifest(path, replace=False):
    path = Path(path).resolve()
    spec, base = read_json(path), path.parent
    root = resolve(base, spec["output_root"])
    protected = [resolve(base, j["background"]) for j in spec["jobs"]]
    if spec.get("product"):
        protected.append(resolve(base, spec["product"]))
    if spec.get("product_mask"):
        protected.append(resolve(base, spec["product_mask"]))
    if spec.get("light"):
        protected += [resolve(base, spec["light"][key]) for key in ("photo", "recipe")]
        if spec["light"].get("exclusion_mask"):
            protected.append(resolve(base, spec["light"]["exclusion_mask"]))
    targets = []
    for job in spec["jobs"]:
        targets.append(target(root, job["output"], protected))
        if job.get("composite", True):
            targets.append(target(root, job["paired_background"], protected))
    require_available(targets, replace)
    entries = []
    for job in spec["jobs"]:
        final, lit, qc = render_job(spec, job, base)
        output = target(root, job["output"], protected)
        save_jpg(final, output)
        paired = output
        if job.get("composite", True):
            paired = target(root, job["paired_background"], protected)
            save_jpg(lit, paired)
        entries.append(dict(job, final=str(output), background=str(paired),
                            unlit_background=str(resolve(base, job["background"])),
                            product_composited=job.get("composite", True),
                            source_product=qc.get("source_product"), qc=qc))
    report = root / "composition-report.json"
    write_json(report, {"entries": entries, "output_root": str(root),
                        "visual_review_required": True, "source_manifest": str(path)})
    return {"report": str(report), "count": len(entries)}


def fit_light(photo_path, bbox, boxes, output):
    photo_path, output = Path(photo_path).resolve(), Path(output).resolve()
    if output == photo_path or output.exists():
        raise FileExistsError("Light recipe must use a new path")
    photo = Image.open(photo_path).convert("RGBA")
    body_box(bbox, photo.size)
    if len(boxes) < 3:
        raise ValueError("Use at least three distributed, quiet ceiling sample boxes")
    rgb, alpha = np.asarray(photo.convert("RGB")), np.asarray(photo.getchannel("A"))
    terms, values = [], []
    for box in boxes:
        l, t, r, b = map(int, body_box(box, photo.size))
        yy, xx = np.mgrid[t:b:4, l:r:4]
        good = alpha[yy, xx] >= 250
        x, y = xx[good]/photo.width-0.5, yy[good]/photo.height-0.5
        terms.append(np.stack([np.ones_like(x), x, y, x*x, x*y, y*y], axis=-1))
        values.append(rgb[yy[good], xx[good]])
    X, Y = np.concatenate(terms), np.concatenate(values)
    if len(X) < 30 or np.linalg.matrix_rank(X) < 6:
        raise ValueError("Insufficiently distributed opaque ceiling samples")
    coef, _, _, _ = np.linalg.lstsq(X, Y, rcond=None)
    data = {"source_size": list(photo.size), "body_bbox": bbox, "sample_boxes": boxes,
            "base_coefficients": coef.tolist(), "sample_rmse": float(np.sqrt(np.mean((X@coef-Y)**2))),
            "method": "quiet ceiling quadratic RGB baseline; visual confirmation still required"}
    write_json(output, data)
    return data


def validate_delivery(data):
    issues = []
    for entry in data["entries"]:
        for field in ("final", "background", "unlit_background"):
            path = Path(entry[field])
            try:
                with Image.open(path) as image:
                    image.load()
                    if image.format != "JPEG" or list(image.size) != entry["size"]:
                        issues.append({"id": entry["id"], "field": field, "error": "format/size"})
            except (OSError, ValueError):
                issues.append({"id": entry["id"], "field": field, "error": "missing/undecodable"})
    return {"count": len(data["entries"]), "issues": issues, "visual_review_required": True}


def finalize_delivery(manifest, destination):
    data = read_json(manifest)
    if not data["entries"] or not all(e.get("approved") is True for e in data["entries"]):
        raise ValueError("Every entry needs explicit approved=true after user confirmation")
    check = validate_delivery(data)
    if check["issues"]:
        raise ValueError("Source delivery images failed validation")
    root = Path(destination).resolve()
    entries, transfers = [], []
    plans = []
    for entry in data["entries"]:
        e = dict(entry)
        kind = e.get("kind", "scene")
        if not re_safe_name(kind):
            raise ValueError("kind must be a simple folder name")
        mapping = {}
        for field, folder in (("final", "final"), ("background", "backgrounds-approved"),
                              ("unlit_background", "backgrounds-approved/unlit")):
            source = Path(e[field]).resolve()
            if not e.get("product_composited", True) and field != "final":
                mapping[field] = mapping["final"]
                continue
            target_path = target(root, str(Path(folder)/kind/source.name))
            mapping[field] = str(target_path)
            plans.append((source, target_path))
        entries.append(dict(e, **mapping))
    destinations = [str(dst) for _, dst in plans]
    if len(set(destinations)) != len(destinations):
        raise ValueError("Final delivery filenames collide")
    for src, dst in plans:
        if dst.exists() and digest(dst) != digest(src):
            raise FileExistsError(f"Refuse a conflicting existing final: {dst}")
    for src, dst in plans:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src != dst:
            shutil.copy2(src, dst)
        sha = digest(src)
        if digest(dst) != sha:
            raise ValueError("Byte-copy integrity check failed")
        transfers.append({"source": str(src), "target": str(dst), "sha256": sha})
    result = {"entries": entries, "whole_sku_complete": True,
              "current_count": len(entries), "approved_count": len(entries), "pending_count": 0}
    write_json(root/"references/approved/delivery-manifest.json", result)
    write_json(root/"references/approved/file-migration-map.json", transfers)
    return {"count": len(entries), "final": str(root/"final"), "automatic_deletion": False}


def re_safe_name(value):
    return isinstance(value, str) and value and all(c.isalnum() or c in "_-" for c in value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export")
    for key in ("source", "output", "output-root"):
        export.add_argument("--"+key, required=True)
    export.add_argument("--size", nargs=2, type=int, required=True)
    export.add_argument("--crop", nargs=4, type=float)
    export.add_argument("--replace", action="store_true")
    compose = sub.add_parser("compose")
    compose.add_argument("--manifest", required=True)
    compose.add_argument("--replace", action="store_true")
    fit = sub.add_parser("fit-light")
    fit.add_argument("--photo", required=True)
    fit.add_argument("--body-bbox", nargs=4, type=int, required=True)
    fit.add_argument("--sample-box", nargs=4, type=int, action="append", required=True)
    fit.add_argument("--output", required=True)
    qc = sub.add_parser("qc")
    qc.add_argument("--manifest", required=True)
    finish = sub.add_parser("finalize")
    finish.add_argument("--manifest", required=True)
    finish.add_argument("--destination", required=True)
    args = parser.parse_args()
    if args.command == "export":
        result = export_scene(args.source, args.output, args.size, args.output_root, args.replace, args.crop)
    elif args.command == "compose":
        result = compose_manifest(args.manifest, args.replace)
    elif args.command == "fit-light":
        result = fit_light(args.photo, args.body_bbox, args.sample_box, args.output)
    elif args.command == "qc":
        result = validate_delivery(read_json(args.manifest))
    else:
        result = finalize_delivery(args.manifest, args.destination)
    print(json.dumps(result, ensure_ascii=False))
    if args.command == "qc" and result["issues"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
