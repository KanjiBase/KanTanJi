"""Where sheet rows come from: CSV uploads, JSON row dumps, Google Drive.

Every source returns ``{sheet name: rows}``, ready for
:func:`kanjibase.importers.sheet_rows.parse_sheets`.
"""

from __future__ import annotations

import csv
import io
import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

Rows = list[list[Any]]

#: The old generator skipped a sheet with this name (publishing settings).
SKIPPED_SHEETS = {"publish"}

_BOMS = (
    (b"\xef\xbb\xbf", "utf-8-sig"),
    (b"\xff\xfe", "utf-16"),
    (b"\xfe\xff", "utf-16"),
)


def decode(raw: bytes) -> str:
    for bom, encoding in _BOMS:
        if raw.startswith(bom):
            return raw.decode(encoding)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1250")  # Czech Excel default


def read_csv(raw: bytes) -> Rows:
    text = decode(raw)
    # Rows have different lengths by design, which defeats csv.Sniffer; the
    # most frequent candidate in the first lines is the delimiter.
    sample = text[:8192]
    delimiter = max((",", ";", "\t"), key=sample.count)
    return [row for row in csv.reader(io.StringIO(text), delimiter=delimiter)]


def read_json_rows(raw: bytes, name: str = "rows") -> dict[str, Rows]:
    """A JSON array of rows (named after the file), or ``{sheet: rows}``."""
    data = json.loads(decode(raw))
    if isinstance(data, list):
        return {name: data}
    if isinstance(data, dict):
        return {str(name): rows for name, rows in data.items()}
    raise ValueError("Expected a JSON array of rows or an object of sheets.")


def read_upload(filename: str, raw: bytes) -> dict[str, Rows]:
    name = filename.rsplit("/", 1)[-1]
    stem = name.rsplit(".", 1)[0] or name
    if name.lower().endswith(".json"):
        return read_json_rows(raw, stem)
    return {stem: read_csv(raw)}


def fetch_google_sheets(service_account_json: str, folder_id: str) -> dict[str, Rows]:  # pragma: no cover - network
    """Every worksheet of every spreadsheet in a Drive folder.

    Port of the old ``read_sheets_google_api`` (service-account auth, read-only
    scopes). The old version kept only the last worksheet of each file; this one
    returns all of them as ``"<spreadsheet> / <worksheet>"``.
    """
    import gspread
    from google.oauth2.service_account import Credentials

    credentials = Credentials.from_service_account_info(
        json.loads(service_account_json),
        scopes=[
            "https://www.googleapis.com/auth/spreadsheets.readonly",
            "https://www.googleapis.com/auth/drive.metadata.readonly",
        ],
    )
    client = gspread.authorize(credentials)
    files = client.list_spreadsheet_files(folder_id=folder_id)
    sheets: dict[str, Rows] = {}
    for file in files:
        if file["name"].strip().lower() in SKIPPED_SHEETS:
            continue
        spreadsheet = client.open_by_key(file["id"])
        for worksheet in spreadsheet.worksheets():
            sheets[f"{file['name']} / {worksheet.title}"] = worksheet.get_all_values()
            logger.info("Read %s / %s", file["name"], worksheet.title)
    return sheets
