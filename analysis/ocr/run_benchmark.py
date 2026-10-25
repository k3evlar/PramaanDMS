"""Run the OCR engines on the fixed sample (Phase 6 benchmark). Runs INSIDE the worker image.

Each (engine, mode) runs in its own process so its peak memory can be measured. Raw per-page
results go to <out>/<group>/<engine>__<mode>.jsonl.gz; evaluate.py scores them.

  docker run --rm --read-only --tmpfs /tmp -e PYTHONPATH=/srv -v <dataset_v3>:/data:ro -v <analysis/ocr>:/bench \
      pramaan-worker:dev python /bench/run_benchmark.py --group trainval

Real phone photos: add `-v <real_capture_set>:/real:ro` and use `--group real --engines ppocrv5_mobile`.
"""
from __future__ import annotations

import argparse
import gzip
import json
import platform
import resource
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path

ENGINES = ("tesseract", "ppocrv5_mobile")  # ppocrv5_server was run once and excluded (D103)
MODES = ("clean", "raw")


def load_page(data_dir: Path, item: dict):
    from app.legalhash.preprocess import load_image
    path = data_dir / item["file"]
    if path.suffix.lower() == ".pdf":
        import numpy as np
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(path))
        try:
            rgb = np.asarray(doc[item["page"] - 1].render(scale=300 / 72).to_pil().convert("RGB")).copy()
        finally:
            doc.close()
        return rgb, 1, "pdf_render", 300
    rgb, orient = load_image(path.read_bytes())
    return rgb, orient, "image", None


def items_for(group: str, data_dir: Path, real_dir: Path, items: Path | None = None) -> list[dict]:
    if items is not None:  # a list made elsewhere, for example analysis/fields/make_pairs.py (Phase 7)
        return json.loads(items.read_text(encoding="utf-8"))["items"]
    if group == "real":
        sys.path.insert(0, str(Path(__file__).parent))
        from real_items import real_items
        return real_items(real_dir, json.loads((data_dir / "labels.json").read_text(encoding="utf-8")))
    return json.loads((Path(__file__).parent / "sample.json").read_text(encoding="utf-8"))["groups"][group]


def child(engine_name: str, mode: str, group: str, data_dir: Path, out_dir: Path, limit: int | None,
          max_side: int | None, real_dir: Path, items_path: Path | None = None) -> None:
    from app.legalhash.ocr import TesseractEngine, make_engine, ocr_page
    from app.legalhash.preprocess import PreprocessConfig
    items = items_for(group, data_dir, real_dir, items_path)[:limit]
    cfg = PreprocessConfig() if mode == "clean" else PreprocessConfig(
        exif=False, orientation=False, page=False, deskew=False, illumination=False, contrast=False,
        denoise=False, resize=False)
    t = time.perf_counter()
    engine = make_engine(engine_name, **({"max_side_len": max_side} if max_side and engine_name != "tesseract" else {}))
    load_s = time.perf_counter() - t
    osd = TesseractEngine() if mode == "clean" else None
    tag = f"{engine_name}__{mode}" + ("" if engine_name == "tesseract" else f"__side{engine.max_side_len}")
    out = out_dir / group / f"{tag}.jsonl.gz"
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out, "wt", encoding="utf-8") as f:
        f.write(json.dumps({"meta": {"engine": engine.describe(), "mode": mode, "group": group, "load_s": round(load_s, 2),
                                     "preprocess_config": asdict(cfg), "python": platform.python_version(),
                                     "cpu": platform.processor() or platform.machine()}}) + "\n")
        for it in items:
            rec = {k: it[k] for k in ("sample_id", "page", "capture", "doc_type", "split")}
            try:
                rgb, orient, src, dpi = load_page(data_dir, it)
                p = ocr_page(rgb, it["page"], engine, exif_orientation=orient, config=cfg, orientation_engine=osd,
                             source=src, render_dpi=dpi)
                rec.update({"ok": True, "result": asdict(p)})
            except Exception as e:  # noqa: BLE001 - a failure is a benchmark result
                rec.update({"ok": False, "error": f"{type(e).__name__}: {e}"[:300]})
            f.write(json.dumps(rec) + "\n")
            f.flush()
    peak_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # Linux reports KB
    print(json.dumps({"run": tag, "engine": engine_name, "mode": mode, "group": group,
                      "peak_rss_mb": round(peak_mb, 1), "load_s": round(load_s, 2)}), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", required=True, help="trainval, test_unseen, real, or any name with --items")
    ap.add_argument("--items", type=Path, default=None, help="JSON file with an 'items' list of pages")
    ap.add_argument("--engines", default=",".join(ENGINES))
    ap.add_argument("--modes", default=",".join(MODES))
    ap.add_argument("--data", type=Path, default=Path("/data"))
    ap.add_argument("--out", type=Path, default=Path(__file__).parent / "results")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--real", type=Path, default=Path("/real"), help="real_capture_set folder (group real)")
    ap.add_argument("--child", nargs=2, metavar=("ENGINE", "MODE"))
    ap.add_argument("--max-side", type=int, default=None, help="RapidOCR max_side_len (default: the adapter's)")
    a = ap.parse_args()
    if a.child:
        child(a.child[0], a.child[1], a.group, a.data, a.out, a.limit, a.max_side, a.real, a.items)
        return
    summary = []
    for e in a.engines.split(","):
        for m in a.modes.split(","):
            t = time.perf_counter()
            cmd = [sys.executable, __file__, "--group", a.group, "--data", str(a.data), "--out", str(a.out), "--real", str(a.real),
                   "--child", e, m] + (["--items", str(a.items)] if a.items else []) + (["--limit", str(a.limit)] if a.limit else [])                 + (["--max-side", str(a.max_side)] if a.max_side else [])
            p = subprocess.run(cmd, capture_output=True, text=True, check=False)  # noqa: S603
            line = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
            info = json.loads(line[-1]) if line else {"engine": e, "mode": m, "error": p.stderr[-500:]}
            info["wall_s"] = round(time.perf_counter() - t, 1)
            summary.append(info)
            print(json.dumps(info), flush=True)
    # One summary file per run, so a later run never overwrites an earlier one.
    for info in summary:
        if "run" in info:
            (a.out / a.group / f"{info['run']}.summary.json").write_text(json.dumps(info, indent=1) + "\n",
                                                                         encoding="utf-8")


if __name__ == "__main__":
    main()
