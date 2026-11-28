"""Import the organizer education datasets.

    python -m app.scripts.import_education_datasets --directory "C:/path/to/csvs"
    python -m app.scripts.import_education_datasets --dry-run
    python -m app.scripts.import_education_datasets --dataset gender_edu_gap
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.core.db import owner_session  # noqa: E402
from app.services import education_ingest  # noqa: E402

DEFAULT_DIR = os.getenv("EDUCATION_DATASETS_DIR", "datasets")


def main() -> int:
    parser = argparse.ArgumentParser(description="Import education indicator datasets")
    parser.add_argument("--directory", default=DEFAULT_DIR)
    parser.add_argument("--dataset", default=None, help="Import one dataset only")
    parser.add_argument("--dry-run", action="store_true", help="Validate without writing")
    args = parser.parse_args()

    root = Path(args.directory)
    targets = (
        {args.dataset: education_ingest.DATASETS[args.dataset]}
        if args.dataset
        else education_ingest.DATASETS
    )
    paths = {key: root / spec["file"] for key, spec in targets.items() if (root / spec["file"]).exists()}
    missing = [spec["file"] for key, spec in targets.items() if key not in paths]
    if missing:
        print(f"MISSING FILES: {', '.join(missing)}")
    if not paths:
        print("No dataset files found. Nothing imported.")
        return 2

    code_index = education_ingest.build_code_index(paths)
    reports = []
    with owner_session() as db:
        indicators = education_ingest.ensure_catalog(db)
        for key, path in paths.items():
            report = education_ingest.ingest_dataset(
                db,
                key=key,
                path=path,
                code_index=code_index,
                indicators=indicators,
                dry_run=args.dry_run,
            )
            reports.append(report.__dict__)
            print(
                f"{key:28s} rows={report.rows:5d} accepted={report.accepted:5d} "
                f"missing={report.missing_values:5d} duplicates={report.duplicates:3d} "
                f"missing_codes={report.missing_codes:4d}"
            )

    print(json.dumps({"dry_run": args.dry_run, "reports": reports}, indent=2)[:2000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
