"""Build the marts and views on top of the warehouse.

    python -m src.transformation.build_marts
"""
from __future__ import annotations

import time

from src.utils import db
from src.utils.config import ROOT

FILES = [
    ROOT / "database" / "marts" / "01_core_marts.sql",
    ROOT / "database" / "marts" / "02_financial_marts.sql",
    ROOT / "database" / "marts" / "03_ml_features.sql",
    ROOT / "database" / "marts" / "04_ml_features_v2.sql",
    ROOT / "database" / "marts" / "05_v3_intelligence_marts.sql",
    ROOT / "database" / "views" / "01_views.sql",
]


def main() -> None:
    with db.connect() as conn:
        for path in FILES:
            started = time.time()
            db.run_sql_file(conn, path)
            print(f"  {path.name:<32} {time.time() - started:6.2f}s")
    _, rows = db.query("""
        SELECT table_name FROM information_schema.tables
        WHERE table_schema = 'marts' ORDER BY 1
    """)
    print(f"\n{len(rows)} marts built:")
    for (name,) in rows:
        print("  marts." + name)


if __name__ == "__main__":
    main()
