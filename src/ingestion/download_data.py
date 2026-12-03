"""Download and validate the raw Olist CSV files into data/raw/."""
from __future__ import annotations

import argparse
import csv
import http.client
import os
import re
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

from src.utils.config import RAW, RAW_FILES

MIRROR = "https://huggingface.co/datasets/MafiaAzulBr/olistcsv/resolve/main/archive"
TIMEOUT_SECONDS = 30
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = 2
COMMIT_ATTEMPTS = 4
CHUNK_SIZE = 64 * 1024
PROGRESS_BYTES = 2 * 1024 * 1024

EXPECTED_HEADERS = {
    "olist_orders_dataset.csv": (
        "order_id", "customer_id", "order_status", "order_purchase_timestamp",
        "order_approved_at", "order_delivered_carrier_date",
        "order_delivered_customer_date", "order_estimated_delivery_date",
    ),
    "olist_order_items_dataset.csv": (
        "order_id", "order_item_id", "product_id", "seller_id",
        "shipping_limit_date", "price", "freight_value",
    ),
    "olist_order_payments_dataset.csv": (
        "order_id", "payment_sequential", "payment_type",
        "payment_installments", "payment_value",
    ),
    "olist_order_reviews_dataset.csv": (
        "review_id", "order_id", "review_score", "review_comment_title",
        "review_comment_message", "review_creation_date",
        "review_answer_timestamp",
    ),
    "olist_customers_dataset.csv": (
        "customer_id", "customer_unique_id", "customer_zip_code_prefix",
        "customer_city", "customer_state",
    ),
    "olist_products_dataset.csv": (
        "product_id", "product_category_name", "product_name_lenght",
        "product_description_lenght", "product_photos_qty",
        "product_weight_g", "product_length_cm", "product_height_cm",
        "product_width_cm",
    ),
    "olist_sellers_dataset.csv": (
        "seller_id", "seller_zip_code_prefix", "seller_city", "seller_state",
    ),
    "olist_geolocation_dataset.csv": (
        "geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng",
        "geolocation_city", "geolocation_state",
    ),
    "product_category_name_translation.csv": (
        "product_category_name", "product_category_name_english",
    ),
}


class DownloadError(RuntimeError):
    """Raised when a source CSV cannot be downloaded or validated."""


class DownloadCommitError(DownloadError):
    """Raised when a validated temporary file cannot be atomically committed."""


def validate_csv(path: Path, name: str) -> None:
    """Validate the expected header and every row without loading the file in memory."""
    expected_header = EXPECTED_HEADERS[name]
    if not path.is_file() or path.stat().st_size == 0:
        raise DownloadError(f"{path} is missing or empty")

    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.reader(stream)
            header = next(reader, None)
            if tuple(header or ()) != expected_header:
                raise DownloadError(f"{path} has an unexpected CSV header")
            row_count = 0
            for row_number, row in enumerate(reader, start=2):
                if len(row) != len(expected_header):
                    raise DownloadError(
                        f"{path} row {row_number} has {len(row)} columns; "
                        f"expected {len(expected_header)}"
                    )
                row_count += 1
            if row_count == 0:
                raise DownloadError(f"{path} has a header but no data rows")
    except (csv.Error, UnicodeError) as exc:
        raise DownloadError(f"{path} is not a readable UTF-8 CSV: {exc}") from exc


def _content_range(response, offset: int) -> int | None:
    value = response.headers.get("Content-Range", "")
    match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+|\*)", value)
    if match is None or int(match.group(1)) != offset:
        raise DownloadError(f"server returned an invalid Content-Range: {value!r}")

    total = match.group(3)
    return None if total == "*" else int(total)


def _download_attempt(url: str, partial: Path) -> None:
    offset = partial.stat().st_size if partial.exists() else 0
    headers = {"Accept-Encoding": "identity"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    request = urllib.request.Request(url, headers=headers)

    try:
        response_context = urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS)
    except urllib.error.HTTPError as exc:
        if offset and exc.code == 416:
            partial.unlink(missing_ok=True)
            raise DownloadError(
                "server rejected the resume range; restarting cleanly"
            ) from exc
        raise

    with response_context as response:
        status = response.getcode()
        content_length = response.headers.get("Content-Length")
        expected_size = int(content_length) if content_length is not None else None

        if status == 206:
            try:
                total_size = _content_range(response, offset)
            except DownloadError:
                partial.unlink(missing_ok=True)
                raise
            if total_size is not None:
                expected_size = total_size
            mode = "ab" if offset else "wb"
        elif status == 200:
            offset = 0
            mode = "wb"
        else:
            raise DownloadError(f"unexpected HTTP status {status}")

        received = offset
        next_progress = received + PROGRESS_BYTES
        print(f"get   {partial.name[:-5]} ...", end=" ", flush=True)
        with partial.open(mode) as output:
            while True:
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                output.write(chunk)
                received += len(chunk)
                if received >= next_progress:
                    if expected_size:
                        progress = min(received / expected_size * 100, 100)
                        print(
                            f"\rget   {partial.name[:-5]} "
                            f"{received / 1e6:.1f}/{expected_size / 1e6:.1f} MB "
                            f"({progress:.0f}%)",
                            end="",
                            flush=True,
                        )
                    else:
                        print(
                            f"\rget   {partial.name[:-5]} {received / 1e6:.1f} MB",
                            end="",
                            flush=True,
                        )
                    next_progress = received + PROGRESS_BYTES

    actual_size = partial.stat().st_size
    if expected_size is not None and actual_size != expected_size:
        raise DownloadError(
            f"incomplete response: received {actual_size} of {expected_size} bytes"
        )
    print(f"\rget   {partial.name[:-5]} {actual_size / 1e6:.1f} MB", flush=True)


def _backup_invalid_target(target: Path) -> Path:
    backup = target.with_name(f"{target.name}.invalid")
    suffix = 1
    while backup.exists():
        backup = target.with_name(f"{target.name}.invalid.{suffix}")
        suffix += 1
    shutil.copy2(target, backup)
    return backup


def _replace_partial(partial: Path, target: Path) -> None:
    for attempt in range(1, COMMIT_ATTEMPTS + 1):
        try:
            os.replace(partial, target)
            return
        except OSError as exc:
            if attempt == COMMIT_ATTEMPTS:
                raise DownloadCommitError(
                    f"could not finalize validated {partial.name}: {exc}; "
                    "the .part file is retained"
                ) from exc
            delay = 0.5 * (2 ** (attempt - 1))
            print(f"\nfile is temporarily locked; retrying rename in {delay}s", flush=True)
            time.sleep(delay)


def _finalize_download(partial: Path, target: Path, name: str) -> None:
    if target.exists():
        try:
            validate_csv(target, name)
        except DownloadError:
            backup = _backup_invalid_target(target)
            print(f"preserved invalid existing file as {backup.name}")
        else:
            partial.unlink()
            print(f"skip  {name} (already valid)")
            return

    _replace_partial(partial, target)
    print(f"saved {target}")


def download_file(name: str, target: Path) -> None:
    partial = target.with_name(f"{target.name}.part")
    url = f"{MIRROR}/{name}"
    retry_errors = (
        DownloadError,
        OSError,
        TimeoutError,
        urllib.error.URLError,
        http.client.HTTPException,
    )

    if partial.exists():
        try:
            validate_csv(partial, name)
        except DownloadError:
            pass
        else:
            _finalize_download(partial, target, name)
            return

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            _download_attempt(url, partial)
            try:
                validate_csv(partial, name)
            except DownloadError:
                partial.unlink(missing_ok=True)
                raise

            _finalize_download(partial, target, name)
            return
        except DownloadCommitError:
            raise
        except retry_errors as exc:
            if attempt == MAX_ATTEMPTS:
                raise DownloadError(
                    f"failed to download {name} after {MAX_ATTEMPTS} attempts: {exc}"
                ) from exc
            delay = BACKOFF_SECONDS * (2 ** (attempt - 1))
            print(
                f"\nretry {attempt}/{MAX_ATTEMPTS - 1} for {name} "
                f"in {delay}s: {exc}",
                flush=True,
            )
            time.sleep(delay)


def run(local_data: bool = False) -> None:
    RAW.mkdir(parents=True, exist_ok=True)

    if local_data:
        invalid = []
        for name in RAW_FILES:
            try:
                validate_csv(RAW / name, name)
            except (DownloadError, OSError) as exc:
                invalid.append(f"{name}: {exc}")
        if invalid:
            raise SystemExit(
                "local-data mode requires all valid source CSVs in data/raw/:\n  "
                + "\n  ".join(invalid)
            )
        print(f"local data ready ({len(RAW_FILES)} source files); downloads skipped")
        return

    for name in RAW_FILES:
        target = RAW / name
        if target.exists():
            try:
                validate_csv(target, name)
            except (DownloadError, OSError):
                pass
            else:
                print(f"skip  {name} (already valid)")
                continue
        try:
            download_file(name, target)
        except DownloadError as exc:
            raise SystemExit(
                f"{exc}\nDownload the Kaggle dataset into data/raw/ instead. "
                "Any interrupted .part file is retained for resuming."
            ) from exc
    print("raw data ready")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download the raw Olist CSV files.")
    parser.add_argument(
        "--local-data",
        action="store_true",
        help="validate existing data/raw CSVs and exit without network access",
    )
    args = parser.parse_args()
    run(local_data=args.local_data)


if __name__ == "__main__":
    main()
