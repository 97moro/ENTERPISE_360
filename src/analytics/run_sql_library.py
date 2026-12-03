"""Execute the whole SQL library and export every result to CSV.

    python -m src.analytics.run_sql_library
    python -m src.analytics.run_sql_library --domain logistics
"""
from __future__ import annotations

import argparse
import time

from src.utils import db
from src.utils.config import PROCESSED, ROOT

OUT = PROCESSED / "query_results"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain", help="only run one domain folder")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    total = 0
    failures = []
    started_all = time.time()

    for folder in sorted((ROOT / "sql").iterdir()):
        if not folder.is_dir() or (args.domain and folder.name != args.domain):
            continue
        for path in sorted(folder.glob("*.sql")):
            started = time.time()
            try:
                df = db.to_df(path.read_text())
            except Exception as exc:  # noqa: BLE001
                failures.append((f"{folder.name}/{path.name}", str(exc).strip().splitlines()[0]))
                print(f"  FAIL {folder.name}/{path.name}: {str(exc).strip().splitlines()[0]}")
                continue
            df.to_csv(OUT / f"{folder.name}__{path.stem}.csv", index=False)
            total += 1
            print(f"  {folder.name}/{path.name:<38} rows={len(df):>6}  {time.time() - started:5.2f}s")

    print(f"\n{total} queries exported to data/processed/query_results "
          f"in {time.time() - started_all:.1f}s")
    if failures:
        print(f"{len(failures)} failed:")
        for name, err in failures:
            print(f"  {name}: {err}")


if __name__ == "__main__":
    main()
