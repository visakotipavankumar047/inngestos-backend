"""Core parsing, hybrid column mapping, normalization, and validation logic."""

from __future__ import annotations

import csv
import io
import json
import math
import re
import sys
from datetime import date, datetime, time, timedelta
from typing import Any

from openpyxl import load_workbook

if sys.platform == "emscripten":
    from difflib import SequenceMatcher

    def _token_sort_ratio(left: str, right: str) -> float:
        return 100 * SequenceMatcher(
            None, " ".join(sorted(left.split())), " ".join(sorted(right.split()))
        ).ratio()
else:
    from rapidfuzz.fuzz import token_sort_ratio as _token_sort_ratio

MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB

# German/English domain aliases for construction & subcontractor data
ALIASES: dict[str, list[str]] = {
    "company_name": ["firmenname", "firma", "unternehmen", "company", "subcontractor", "name"],
    "contact_person": ["ansprechpartner", "kontakt", "contact", "contact_name", "ansprechpartner_name"],
    "email": ["e-mail", "e_mail", "email", "mail", "email_address", "kontakt_email"],
    "employee_count": [
        "mitarbeiteranzahl",
        "mitarbeiter",
        "employees",
        "staff",
        "headcount",
        "anzahl_mitarbeiter",
    ],
    "trade_category": ["gewerk", "gewerk_kategorie", "trade", "category", "branche"],
    "certification_expiry": [
        "zertifikat_ablauf",
        "ablaufdatum",
        "expiry",
        "expiry_date",
        "valid_until",
        "gueltig_bis",
    ],
    "external_id": ["id", "external_id", "lieferanten_id", "steuernummer", "tax_id", "code"],
    "phone": ["telefon", "tel", "phone", "telefonnummer", "mobil"],
}

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d")
TRUE_VALUES = {"true", "1", "yes", "ja", "y", "wahr"}
FALSE_VALUES = {"false", "0", "no", "nein", "n", "falsch"}


def normalize_header(value: str) -> str:
    cleaned = value.strip().lower()
    cleaned = re.sub(r"[\s\-./]+", "_", cleaned)
    cleaned = re.sub(r"[^a-z0-9_äöüß]", "", cleaned)
    return cleaned.strip("_")


def parse_file_bytes(
    filename: str, content: bytes, sheet_name: str | None = None
) -> dict[str, Any]:
    if len(content) > MAX_FILE_BYTES:
        raise ValueError(f"File exceeds {MAX_FILE_BYTES // (1024 * 1024)} MB limit.")

    lower = filename.lower()
    sheets: list[str] = []
    active_sheet: str | None = None

    if lower.endswith(".csv"):
        file_type = "csv"
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("cp1252", errors="replace")
        try:
            dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(io.StringIO(text), dialect=dialect)
        if not reader.fieldnames:
            raise ValueError("CSV file has no header row.")
        headers = [h.strip() for h in reader.fieldnames if h is not None]
        rows = []
        for row in reader:
            if None in row:
                raise ValueError(f"CSV row {reader.line_num} has more values than the header.")
            rows.append({key.strip(): value or "" for key, value in row.items()})
    elif lower.endswith(".json"):
        file_type = "json"
        try:
            payload = json.loads(content.decode("utf-8-sig"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON: {exc.msg}") from exc
        if isinstance(payload, dict) and "records" in payload and isinstance(payload["records"], list):
            payload = payload["records"]
        if not isinstance(payload, list) or not all(isinstance(item, dict) for item in payload):
            raise ValueError("JSON must be an array of objects.")
        headers = list(dict.fromkeys(k for item in payload for k in item))
        rows = [{h: item.get(h, "") for h in headers} for item in payload]
    elif lower.endswith(".xlsx"):
        file_type = "xlsx"
        try:
            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as exc:
            raise ValueError(f"Unable to read XLSX file: {exc}") from exc
        sheets = list(wb.sheetnames)
        if not sheets:
            raise ValueError("Workbook contains no worksheets.")
        active_sheet = sheet_name if sheet_name in sheets else sheets[0]
        ws = wb[active_sheet]
        raw_rows = list(ws.iter_rows(values_only=True))
        wb.close()
        if not raw_rows:
            raise ValueError("Selected worksheet is empty.")
        headers = [str(cell).strip() if cell is not None else f"column_{i + 1}" for i, cell in enumerate(raw_rows[0])]
        rows = [
            {header: _spreadsheet_value(cell) for header, cell in zip(headers, r)}
            for r in raw_rows[1:]
            if any(c is not None and str(c).strip() != "" for c in r)
        ]
    elif lower.endswith(".xls"):
        raise ValueError("Legacy .xls binary format is not supported yet. Export as .xlsx or .csv.")
    else:
        raise ValueError("Unsupported file format. Upload a CSV, XLSX, or JSON file.")

    if not rows:
        raise ValueError("The file contains no data rows.")
    if not all(header.strip() for header in headers) or len(headers) != len(set(headers)):
        raise ValueError("Column headers must be non-empty and unique.")
    profiles = profile_columns(headers, rows)
    return {
        "file_name": filename,
        "file_type": file_type,
        "sheets": sheets,
        "active_sheet": active_sheet,
        "headers": headers,
        "total_rows": len(rows),
        "columns": profiles,
        "rows": rows,
        "preview": rows[:25],
    }


def _spreadsheet_value(cell: Any) -> Any:
    if isinstance(cell, (date, time)):
        return cell.isoformat()
    if isinstance(cell, timedelta):
        return str(cell)
    return "" if cell is None else cell


def _infer_type(values: list[Any]) -> str:
    non_empty = [str(v).strip() for v in values if v is not None and str(v).strip() != ""]
    if not non_empty:
        return "string"
    if all(EMAIL_RE.match(v) for v in non_empty):
        return "email"
    if all(v.lower() in TRUE_VALUES | FALSE_VALUES for v in non_empty):
        return "boolean"
    if all(_parse_number(v) is not None for v in non_empty):
        return "number"
    if all(_parse_date(v) is not None for v in non_empty):
        return "date"
    return "string"


def profile_columns(headers: list[str], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    profiles = []
    for h in headers:
        vals = [r.get(h, "") for r in rows]
        missing = sum(1 for v in vals if v is None or str(v).strip() == "")
        samples = [str(v).strip() for v in vals if v is not None and str(v).strip() != ""][:3]
        profiles.append(
            {
                "column": h,
                "inferred_type": _infer_type(vals[:100]),
                "missing_count": missing,
                "samples": samples,
            }
        )
    return profiles


def suggest_mappings(
    source_columns: list[str],
    target_fields: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    field_names = [f["field_name"] for f in target_fields]
    norm_to_field = {normalize_header(name): name for name in field_names}

    alias_to_field: dict[str, str] = {}
    for field in target_fields:
        fname = field["field_name"]
        for alias in ALIASES.get(fname, []):
            alias_to_field[normalize_header(alias)] = fname
        for alias in field.get("aliases") or []:
            alias_to_field[normalize_header(alias)] = fname

    for src in source_columns:
        norm_src = normalize_header(src)

        if src in field_names:
            results.append(
                {
                    "source_column": src,
                    "target_field": src,
                    "confidence": 1.0,
                    "matching_method": "exact",
                }
            )
            continue

        if norm_src in norm_to_field:
            results.append(
                {
                    "source_column": src,
                    "target_field": norm_to_field[norm_src],
                    "confidence": 0.96,
                    "matching_method": "normalized",
                }
            )
            continue

        if norm_src in alias_to_field:
            results.append(
                {
                    "source_column": src,
                    "target_field": alias_to_field[norm_src],
                    "confidence": 0.92,
                    "matching_method": "alias",
                }
            )
            continue

        best_field = None
        best_score = 0.0
        for fname in field_names:
            candidates = [normalize_header(fname)] + [normalize_header(a) for a in ALIASES.get(fname, [])]
            score = max(_token_sort_ratio(norm_src, cand) for cand in candidates) / 100.0
            if score > best_score:
                best_score = score
                best_field = fname

        if best_field and best_score >= 0.72:
            results.append(
                {
                    "source_column": src,
                    "target_field": best_field,
                    "confidence": round(best_score, 2),
                    "matching_method": "fuzzy",
                }
            )
        else:
            results.append(
                {
                    "source_column": src,
                    "target_field": None,
                    "confidence": round(best_score, 2) if best_score > 0 else 0.0,
                    "matching_method": "unmatched",
                }
            )
    return results


def _parse_number(raw: Any) -> float | None:
    s = str(raw).strip()
    if not s:
        return None
    # Handle German locale decimals like "1.234,56" or "42,5"
    if "," in s and "." in s and s.rfind(",") > s.rfind("."):
        s = s.replace(".", "").replace(",", ".")
    elif "," in s and "." not in s:
        s = s.replace(",", ".")
    try:
        value = float(s)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _parse_date(raw: Any) -> str | None:
    if isinstance(raw, datetime):
        return raw.strftime("%Y-%m-%d")
    s = str(raw).strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s).date().isoformat()
    except ValueError:
        pass
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _parse_bool(raw: Any) -> bool | None:
    if isinstance(raw, bool):
        return raw
    s = str(raw).strip().lower()
    if s in TRUE_VALUES:
        return True
    if s in FALSE_VALUES:
        return False
    return None


def validate_and_transform(
    rows: list[dict[str, Any]],
    mappings: dict[str, str],
    schema_fields: list[dict[str, Any]],
) -> dict[str, Any]:
    field_by_name = {f["field_name"]: f for f in schema_fields}
    seen_unique: dict[str, dict[str, int]] = {
        f["field_name"]: {} for f in schema_fields if f.get("is_unique")
    }

    records: list[dict[str, Any]] = []
    valid_count = 0
    invalid_count = 0
    all_errors: list[dict[str, Any]] = []

    for idx, raw_row in enumerate(rows, start=1):
        transformed: dict[str, Any] = {}
        row_errors: list[dict[str, Any]] = []

        for src_col, target_field in mappings.items():
            if not target_field or target_field not in field_by_name:
                continue
            raw_val = raw_row.get(src_col, "")
            val = raw_val.strip() if isinstance(raw_val, str) else raw_val
            transformed[target_field] = val

        for fname, field in field_by_name.items():
            dtype = field.get("data_type", "string")
            val = transformed.get(fname, "")
            is_empty = val is None or (isinstance(val, str) and val.strip() == "")

            if is_empty and field.get("default_value") not in (None, ""):
                val = field["default_value"]
                transformed[fname] = val
                is_empty = False

            if is_empty:
                if field.get("is_required"):
                    row_errors.append(
                        {
                            "row_number": idx,
                            "field_name": fname,
                            "error_code": "REQUIRED_MISSING",
                            "error_message": f"Required field '{fname}' is missing.",
                            "original_value": "",
                        }
                    )
                continue

            if dtype == "email":
                norm = str(val).strip().lower()
                if not EMAIL_RE.match(norm):
                    row_errors.append(
                        {
                            "row_number": idx,
                            "field_name": fname,
                            "error_code": "INVALID_EMAIL",
                            "error_message": f"'{val}' is not a valid email address.",
                            "original_value": str(val),
                        }
                    )
                else:
                    transformed[fname] = norm
            elif dtype in ("number", "integer"):
                num = _parse_number(val)
                if num is None or (dtype == "integer" and not num.is_integer()):
                    row_errors.append(
                        {
                            "row_number": idx,
                            "field_name": fname,
                            "error_code": "INVALID_NUMBER",
                            "error_message": f"'{val}' is not a valid {dtype}.",
                            "original_value": str(val),
                        }
                    )
                else:
                    transformed[fname] = int(num) if dtype == "integer" else num
            elif dtype == "date":
                iso = _parse_date(val)
                if iso is None:
                    row_errors.append(
                        {
                            "row_number": idx,
                            "field_name": fname,
                            "error_code": "INVALID_DATE",
                            "error_message": f"'{val}' is not a recognized date format.",
                            "original_value": str(val),
                        }
                    )
                else:
                    transformed[fname] = iso
            elif dtype == "boolean":
                b = _parse_bool(val)
                if b is None:
                    row_errors.append(
                        {
                            "row_number": idx,
                            "field_name": fname,
                            "error_code": "INVALID_BOOLEAN",
                            "error_message": f"'{val}' is not a valid boolean.",
                            "original_value": str(val),
                        }
                    )
                else:
                    transformed[fname] = b
            else:
                transformed[fname] = str(val).strip()

            if field.get("is_unique") and fname in seen_unique:
                key = str(transformed[fname]).strip().lower()
                if key in seen_unique[fname]:
                    row_errors.append(
                        {
                            "row_number": idx,
                            "field_name": fname,
                            "error_code": "DUPLICATE_VALUE",
                            "error_message": f"Duplicate value '{transformed[fname]}' (first seen on row {seen_unique[fname][key]}).",
                            "original_value": str(val),
                        }
                    )
                else:
                    seen_unique[fname][key] = idx

        status = "invalid" if row_errors else "valid"
        if row_errors:
            invalid_count += 1
            all_errors.extend(row_errors)
        else:
            valid_count += 1

        records.append(
            {
                "row_number": idx,
                "status": status,
                "raw_data": raw_row,
                "transformed_data": transformed,
                "errors": row_errors,
            }
        )

    return {
        "total_rows": len(rows),
        "valid_rows": valid_count,
        "failed_rows": invalid_count,
        "errors": all_errors,
        "records": records,
    }
