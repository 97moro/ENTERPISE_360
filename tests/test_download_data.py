from __future__ import annotations

import io
import tempfile
import urllib.error
import unittest
from pathlib import Path
from unittest import mock

from src.ingestion import download_data


ITEMS_HEADER = (
    "order_id,order_item_id,product_id,seller_id,shipping_limit_date,price,"
    "freight_value\n"
)
ITEMS_ROW = "order-1,1,product-1,seller-1,2017-01-01,10.00,2.00\n"
ITEMS_CSV = (ITEMS_HEADER + ITEMS_ROW).encode()


class FakeResponse:
    def __init__(self, body: bytes, status: int, headers: dict[str, str]):
        self.body = io.BytesIO(body)
        self.status = status
        self.headers = headers

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return self.body.__exit__(*exc_info)

    def getcode(self):
        return self.status

    def read(self, size: int = -1):
        return self.body.read(size)


class DownloadDataTest(unittest.TestCase):
    def test_resumes_partial_download_and_renames_only_valid_csv(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "olist_order_items_dataset.csv"
            partial = target.with_name(target.name + ".part")
            partial.write_bytes(ITEMS_CSV[:20])
            remaining = ITEMS_CSV[20:]
            response = FakeResponse(
                remaining,
                206,
                {
                    "Content-Length": str(len(remaining)),
                    "Content-Range": f"bytes 20-{len(ITEMS_CSV) - 1}/{len(ITEMS_CSV)}",
                },
            )

            with mock.patch.object(
                download_data.urllib.request, "urlopen", return_value=response
            ) as urlopen:
                download_data.download_file(target.name, target)

            request = urlopen.call_args.args[0]
            self.assertEqual(request.get_header("Range"), "bytes=20-")
            self.assertEqual(
                urlopen.call_args.kwargs["timeout"], download_data.TIMEOUT_SECONDS
            )
            self.assertEqual(target.read_bytes(), ITEMS_CSV)
            self.assertFalse(partial.exists())

    def test_restarts_from_zero_when_server_ignores_range_request(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "olist_order_items_dataset.csv"
            partial = target.with_name(target.name + ".part")
            partial.write_bytes(b"stale partial bytes")
            response = FakeResponse(
                ITEMS_CSV,
                200,
                {"Content-Length": str(len(ITEMS_CSV))},
            )

            with mock.patch.object(
                download_data.urllib.request, "urlopen", return_value=response
            ) as urlopen:
                download_data.download_file(target.name, target)

            request = urlopen.call_args.args[0]
            self.assertEqual(request.get_header("Range"), "bytes=19-")
            self.assertEqual(target.read_bytes(), ITEMS_CSV)

    def test_restarts_from_zero_when_server_rejects_stale_range(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "olist_order_items_dataset.csv"
            partial = target.with_name(target.name + ".part")
            partial.write_bytes(b"stale partial bytes")
            url = f"{download_data.MIRROR}/{target.name}"
            range_error = urllib.error.HTTPError(
                url, 416, "Range Not Satisfiable", {}, None
            )
            response = FakeResponse(
                ITEMS_CSV,
                200,
                {"Content-Length": str(len(ITEMS_CSV))},
            )

            with (
                mock.patch.object(
                    download_data.urllib.request,
                    "urlopen",
                    side_effect=[range_error, response],
                ) as urlopen,
                mock.patch.object(download_data.time, "sleep"),
            ):
                download_data.download_file(target.name, target)

            first_request = urlopen.call_args_list[0].args[0]
            second_request = urlopen.call_args_list[1].args[0]
            self.assertEqual(first_request.get_header("Range"), "bytes=19-")
            self.assertIsNone(second_request.get_header("Range"))
            self.assertEqual(target.read_bytes(), ITEMS_CSV)

    def test_retries_windows_file_lock_without_redownloading(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "olist_order_items_dataset.csv"
            response = FakeResponse(
                ITEMS_CSV,
                200,
                {"Content-Length": str(len(ITEMS_CSV))},
            )
            replace_file = download_data.os.replace
            replace_calls = 0

            def replace_with_transient_lock(source, destination):
                nonlocal replace_calls
                replace_calls += 1
                if replace_calls == 1:
                    raise PermissionError("file is being used")
                replace_file(source, destination)

            with (
                mock.patch.object(
                    download_data.urllib.request, "urlopen", return_value=response
                ) as urlopen,
                mock.patch.object(
                    download_data,
                    "_replace_partial",
                    wraps=download_data._replace_partial,
                ) as replace_partial,
                mock.patch.object(
                    download_data.os, "replace", side_effect=replace_with_transient_lock
                ),
                mock.patch.object(download_data.time, "sleep"),
            ):
                download_data.download_file(target.name, target)

            self.assertEqual(urlopen.call_count, 1)
            self.assertEqual(replace_partial.call_count, 1)
            self.assertEqual(replace_calls, 2)
            self.assertEqual(target.read_bytes(), ITEMS_CSV)

    def test_validated_partial_is_committed_without_network_access(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "olist_order_items_dataset.csv"
            partial = target.with_name(target.name + ".part")
            partial.write_bytes(ITEMS_CSV)

            with mock.patch.object(
                download_data.urllib.request, "urlopen"
            ) as urlopen:
                download_data.download_file(target.name, target)

            urlopen.assert_not_called()
            self.assertEqual(target.read_bytes(), ITEMS_CSV)
            self.assertFalse(partial.exists())

    def test_retries_after_timeout_and_reports_success(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "olist_order_items_dataset.csv"
            response = FakeResponse(
                ITEMS_CSV,
                200,
                {"Content-Length": str(len(ITEMS_CSV))},
            )
            with (
                mock.patch.object(
                    download_data.urllib.request,
                    "urlopen",
                    side_effect=[TimeoutError("connection stalled"), response],
                ) as urlopen,
                mock.patch.object(download_data.time, "sleep") as sleep,
            ):
                download_data.download_file(target.name, target)

            self.assertEqual(urlopen.call_count, 2)
            sleep.assert_called_once_with(download_data.BACKOFF_SECONDS)
            self.assertEqual(target.read_bytes(), ITEMS_CSV)

    def test_local_data_mode_requires_all_valid_files_without_network(self):
        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp)
            (raw / "olist_order_items_dataset.csv").write_bytes(ITEMS_CSV)
            with (
                mock.patch.object(download_data, "RAW", raw),
                mock.patch.dict(
                    download_data.RAW_FILES,
                    {"olist_order_items_dataset.csv": "stg_order_items"},
                    clear=True,
                ),
                mock.patch.object(download_data.urllib.request, "urlopen") as urlopen,
            ):
                download_data.run(local_data=True)

            urlopen.assert_not_called()

    def test_existing_valid_file_is_not_downloaded_or_replaced(self):
        with tempfile.TemporaryDirectory() as temp:
            raw = Path(temp)
            target = raw / "olist_order_items_dataset.csv"
            target.write_bytes(ITEMS_CSV)
            with (
                mock.patch.object(download_data, "RAW", raw),
                mock.patch.dict(
                    download_data.RAW_FILES,
                    {"olist_order_items_dataset.csv": "stg_order_items"},
                    clear=True,
                ),
                mock.patch.object(download_data.urllib.request, "urlopen") as urlopen,
            ):
                download_data.run()

            urlopen.assert_not_called()
            self.assertEqual(target.read_bytes(), ITEMS_CSV)

    def test_invalid_existing_file_is_preserved_when_replaced(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "olist_order_items_dataset.csv"
            target.write_bytes(b"old file that is not valid CSV")
            response = FakeResponse(
                ITEMS_CSV,
                200,
                {"Content-Length": str(len(ITEMS_CSV))},
            )
            with mock.patch.object(
                download_data.urllib.request, "urlopen", return_value=response
            ):
                download_data.download_file(target.name, target)

            self.assertEqual(target.read_bytes(), ITEMS_CSV)
            self.assertEqual(
                target.with_name(target.name + ".invalid").read_bytes(),
                b"old file that is not valid CSV",
            )


if __name__ == "__main__":
    unittest.main()
