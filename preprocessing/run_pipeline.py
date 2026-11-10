"""AcadLink-AI — preprocessing pipeline (Steps 0 → 8).

Usage (from the repository root or from preprocessing/):
    python preprocessing/run_pipeline.py            # uses the OCR cache if present
    python preprocessing/run_pipeline.py --no-cache # re-runs OCR from scratch (~5 min)

Inputs : data_collection/ (never modified)
Outputs: preprocessing/output/, preprocessing/reports/, preprocessing/interim/
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src import catalog, chunk, clean, config, dedup, extract, inventory, segment, tools, validate  # noqa: E402


def log(step: str, msg: str) -> None:
    print(f"[{step}] {msg}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-cache", action="store_true", help="ignore the OCR cache and re-run Tesseract")
    args = ap.parse_args()
    t0 = time.time()
    for d in (config.OUTPUT_DIR, config.REPORTS_DIR, config.CLEAN_TEXT_DIR, config.RAW_TEXT_DIR):
        d.mkdir(parents=True, exist_ok=True)

    inv = inventory.main(use_cache=not args.no_cache)
    log("0 inventory", f"{len(inv)} files")

    docs, excluded = catalog.main(inv)
    log("1 catalog", f"{len(docs)} documents included, {len(excluded)} excluded")
    for e in excluded:
        if e["doc_uid"].endswith(":?"):
            print(f"   WARNING: no sources.json record -> skipped: {e['source_file']}")

    extracted = extract.main(docs, use_cache=not args.no_cache)
    log("2 extract", f"{len(extracted)} documents extracted")

    cleaned, clean_logs, doc_texts = {}, {}, {}
    for d in docs:
        raw = (config.RAW_TEXT_DIR / (d["doc_uid"].replace(":", "__") + ".txt")).read_text(encoding="utf-8")
        text, lg = clean.clean(raw, ocr=d["extraction_method"] == "ocr")
        cleaned[d["doc_uid"]] = text
        clean_logs[d["doc_uid"]] = lg
        doc_texts[d["doc_uid"]] = text
        (config.CLEAN_TEXT_DIR / (d["doc_uid"].replace(":", "__") + ".txt")).write_text(text, encoding="utf-8")
    log("3 clean", f"{sum(l['chars_before'] for l in clean_logs.values())} -> "
                   f"{sum(l['chars_after'] for l in clean_logs.values())} characters")

    all_chunks, seg_summary = [], {}
    for d in docs:
        mode, units = segment.segment(d, cleaned[d["doc_uid"]])
        info = extracted[d["doc_uid"]]
        page_conf = {str(k): v for k, v in info.get("page_confidence", {}).items()}
        low = {str(k): v for k, v in info.get("low_conf_numbers", {}).items()}
        dis = {str(k): v for k, v in info.get("number_disagreements", {}).items()}
        chs = chunk.build_chunks(d, mode, units, page_conf, low, dis)
        seg_summary[d["doc_uid"]] = {"mode": mode, "units": len(units), "chunks": len(chs)}
        all_chunks += chs
    log("4 segment", f"{sum(s['units'] for s in seg_summary.values())} structural units")
    log("5-6 chunk", f"{len(all_chunks)} chunks before dedup")

    final, dd = dedup.run(all_chunks, doc_texts)
    dedup.write_report(dd, config.REPORTS_DIR / "dedup_report.md")
    log("7 dedup", f"{len(all_chunks) - len(final)} removed -> {len(final)} chunks")

    cat = json.loads((config.OUTPUT_DIR / "documents_catalog.json").read_text(encoding="utf-8"))
    kept_docs = {c["doc_uid"] for c in final}
    for d in cat["documents"]:
        d["chunk_count"] = sum(1 for c in final if c["doc_uid"] == d["doc_uid"])
    dropped = [d for d in cat["documents"] if d["doc_uid"] not in kept_docs]
    for d in dropped:
        cat["excluded"].append({"doc_uid": d["doc_uid"], "source_file": d["source_file"],
                                "verification_status": d["verification_status"],
                                "reason": config.PREFERRED_DUPLICATE["reason"] if d["doc_uid"] == config.PREFERRED_DUPLICATE["drop"]
                                else "كل أجزائها مكررة في وثيقة أخرى"})
    cat["documents"] = [d for d in cat["documents"] if d["doc_uid"] in kept_docs]
    (config.OUTPUT_DIR / "documents_catalog.json").write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")

    with open(config.OUTPUT_DIR / "chunks.jsonl", "w", encoding="utf-8") as f:
        for c in final:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    errors = validate.check(final, cat)
    st = validate.stats(final, cat)
    st["segmentation"] = seg_summary
    st["cleaning"] = {k: {"chars_before": v["chars_before"], "chars_after": v["chars_after"],
                          "repeated_lines_removed": len(v["repeated_lines_removed"]),
                          "noise_lines_removed": v["noise_lines_removed"]} for k, v in clean_logs.items()}
    st["dedup_removed"] = len(dd["removed"])
    (config.OUTPUT_DIR / "stats.json").write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    ocr_info = {u: {"page_confidence": v.get("page_confidence", {})} for u, v in extracted.items()}
    (config.REPORTS_DIR / "review_report.md").write_text(validate.review_report(final, cat, ocr_info), encoding="utf-8")
    with open(config.REPORTS_DIR / "sample_chunks.md", "w", encoding="utf-8") as f:
        f.write("# عينة عشوائية من 10 أجزاء (seed = 42)\n\n")
        for c in validate.sample(final):
            f.write(f"## `{c['chunk_id']}` — {c['word_count']} كلمة — `{c['verification_status']}`\n\n```text\n{c['text']}\n```\n\n")
    log("8 validate", f"{len(errors)} errors; {st['chunks_needing_review']} chunks need review")
    for e in errors:
        print("   ERROR:", e)
    log("done", f"{round(time.time() - t0)} s")
    return 1 if errors else 0


def safe_main() -> int:
    try:
        return main()
    except tools.MissingTool as e:
        print("\n[!] A new or modified document needs an external tool that is not installed:")
        print("    " + str(e))
        print("    See README §8 (Windows / Linux setup). Unchanged documents never need these tools.")
        return 2


if __name__ == "__main__":
    sys.exit(safe_main())
