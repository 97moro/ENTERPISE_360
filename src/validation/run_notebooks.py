"""Execute every notebook end to end and record what happened.

The V1 tracker claimed the notebooks ran; nothing in the repository proved it.
This script runs each notebook with a real kernel, writes the outputs back into
the .ipynb (so a reader sees the numbers, not empty cells) and writes a report
with pass/fail and timings.

    python -m src.validation.run_notebooks
    python -m src.validation.run_notebooks --only 01_data_quality_audit
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

import nbformat
from nbclient import NotebookClient

from src.utils.config import NOTEBOOKS, REPORTS

OUT = REPORTS / "validation"


def run_one(path: Path, timeout: int = 600) -> dict:
    started = time.time()
    nb = nbformat.read(path, as_version=4)
    client = NotebookClient(nb, timeout=timeout, kernel_name="python3",
                            resources={"metadata": {"path": str(NOTEBOOKS)}})
    record = {"notebook": path.name, "cells": len(nb.cells), "status": "PASS"}
    try:
        client.execute()
        nbformat.write(nb, path)
        record["cells_with_output"] = sum(1 for c in nb.cells
                                          if c.cell_type == "code" and c.get("outputs"))
    except Exception as exc:  # noqa: BLE001 - report, do not crash the sweep
        record["status"] = "FAIL"
        record["error"] = f"{type(exc).__name__}: {str(exc)[:400]}"
    record["seconds"] = round(time.time() - started, 1)
    return record


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="run a single notebook by name (without .ipynb)")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    paths = sorted(NOTEBOOKS.glob("*.ipynb"))
    if args.only:
        paths = [p for p in paths if p.stem == args.only]

    records = []
    for path in paths:
        record = run_one(path)
        records.append(record)
        print(f"  {record['notebook']:<38} {record['status']:<5} {record['seconds']:>6.1f}s "
              f"cells={record['cells']} out={record.get('cells_with_output', 0)}"
              + (f"  {record.get('error', '')[:80]}" if record["status"] == "FAIL" else ""))

    failures = [r for r in records if r["status"] == "FAIL"]
    payload = {"generated_at": datetime.now().isoformat(timespec="seconds"),
               "notebooks": records, "failures": failures,
               "total_seconds": round(sum(r["seconds"] for r in records), 1)}
    (OUT / "notebook_runs.json").write_text(json.dumps(payload, indent=2))

    lines = ["# Notebook execution report", "",
             f"Generated: {payload['generated_at']}", "",
             f"{len(records)} notebooks, {len(failures)} failures, "
             f"{payload['total_seconds']}s total.", "",
             "| Notebook | Status | Seconds | Cells | Cells with output |", "|---|---|---|---|---|"]
    for r in records:
        lines.append(f"| {r['notebook']} | {r['status']} | {r['seconds']} | {r['cells']} | "
                     f"{r.get('cells_with_output', 0)} |")
    if failures:
        lines += ["", "## Failures", ""]
        for r in failures:
            lines.append(f"* **{r['notebook']}**: `{r['error']}`")
    (OUT / "NOTEBOOKS.md").write_text("\n".join(lines) + "\n")

    print(f"\n{len(records)} notebooks, {len(failures)} failures")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
