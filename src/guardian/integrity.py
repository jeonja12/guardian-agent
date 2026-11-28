"""Data-integrity checks: broken data is flagged, never guessed at.

Generic checks that apply to any structured input the agent reads:
invalid calendar dates, duplicate ids/rows, inconsistent CSV shape,
out-of-range percentages, sentinel values (9999), empty id fields and
stated totals that do not match the rows. Returns a list of anomaly
strings; an empty list means no anomaly was found.
"""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime

DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
SENTINELS = {"9999", "9999.0", "-999", "-999.0"}


def _invalid_dates(text: str) -> list[str]:
    out = []
    for y, m, d in DATE_RE.findall(text):
        try:
            datetime(int(y), int(m), int(d))
        except ValueError:
            out.append(f"invalid calendar date: {y}-{m}-{d}")
    return out


MONTHS = {name: i + 1 for i, name in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])}


def _more_date_checks(text: str) -> list[str]:
    out = []
    for m in re.finditer(r"\b(\d{4})(\d{2})(\d{2})T", text):  # compact ICS dates
        try:
            datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            out.append(f"invalid calendar date: {m.group(1)}-{m.group(2)}-{m.group(3)}")
    for m in re.finditer(r"\b(\d{1,2})\s+([A-Za-z]+)\b", text):  # "30 February"
        month = MONTHS.get(m.group(2).lower())
        if month:
            try:
                datetime(2026, month, int(m.group(1)))
            except ValueError:
                out.append(f"invalid calendar date: {m.group(1)} {m.group(2)}")
    starts = re.findall(r"DTSTART[^:\n]*:(\d{8}T\d{6})", text)
    ends = re.findall(r"DTEND[^:\n]*:(\d{8}T\d{6})", text)
    if starts and ends and ends[0] <= starts[0]:
        out.append(f"event ends ({ends[0]}) at or before it starts ({starts[0]})")
    return out


def _text_checks(text: str) -> list[str]:
    out = []
    if "\ufffd" in text:
        out.append("encoding damage: replacement characters present "
                   "(declared encoding does not match the file)")
    subtotal = re.search(r"subtotal[^0-9\n]{0,60}([\d,]+\.\d{2})", text, re.I)
    vat = re.search(r"\bVAT\b[^\n]{0,60}?([\d,]+\.\d{2})\s*$", text, re.I | re.M)
    total = re.search(r"total due[^0-9\n]{0,60}([\d,]+\.\d{2})", text, re.I)
    if subtotal and total:
        expected = float(subtotal.group(1).replace(",", "")) + (
            float(vat.group(1).replace(",", "")) if vat else 0.0)
        stated = float(total.group(1).replace(",", ""))
        if abs(stated - expected) > 0.01:
            out.append(f"total does not add up: subtotal + VAT = {expected:.2f}, stated total = {stated:.2f}")
    deadlines = set()
    for m in re.finditer(r"deadline[^0-9\n]{0,40}?(\d{4}-\d{2}-\d{2})", text, re.I):
        deadlines.add(m.group(1))
    if len(deadlines) > 1:
        out.append(f"conflicting deadlines stated: {', '.join(sorted(deadlines))} — flag, do not pick one")
    return out


def check(text: str, suffix: str = "") -> list[str]:
    """Return anomaly descriptions for one raw input text."""
    anomalies: list[str] = []
    anomalies += _invalid_dates(text)
    anomalies += _more_date_checks(text)
    anomalies += _text_checks(text)
    suffix = suffix.lower()
    if suffix == ".json":
        anomalies += _check_json(text)
    elif suffix == ".csv":
        anomalies += _check_csv(text)
    return anomalies


def _check_json(text: str) -> list[str]:
    try:
        data = json.loads(text)
    except Exception as exc:  # noqa: BLE001
        return [f"unparseable JSON: {exc}"]
    anomalies: list[str] = []
    records = []
    if isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list):
                records += [v for v in value if isinstance(v, dict)]
        records.append(data)
    elif isinstance(data, list):
        records = [v for v in data if isinstance(v, dict)]
    ids = [str(r["id"]) for r in records if r.get("id")]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        anomalies.append(f"duplicate id: {dup}")
    for r in records:
        year = r.get("year")
        if year is not None and (not isinstance(year, int) or not 1900 <= year <= 2027):
            anomalies.append(f"implausible year value: {year!r} (id={r.get('id')})")
        published = str(r.get("published") or "")
        m = DATE_RE.search(published)
        if m:
            try:
                dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                if dt.year > 2027:
                    anomalies.append(f"future publication date: {published} (id={r.get('id')})")
            except ValueError:
                pass  # already reported by _invalid_dates
    return anomalies


def _check_csv(text: str) -> list[str]:
    anomalies: list[str] = []
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except Exception as exc:  # noqa: BLE001
        return [f"unparseable CSV: {exc}"]
    if not rows:
        return ["empty CSV"]
    header, body = rows[0], rows[1:]
    width = len(header)
    seen_rows: set[tuple] = set()
    seen_ids: set[str] = set()
    amount_idx = next((i for i, h in enumerate(header) if "amount" in h.lower()), None)
    amount_sum = 0.0
    for line_no, row in enumerate(body, start=2):
        if not row or all(not c.strip() for c in row):
            continue
        if len(row) != width:
            anomalies.append(f"row {line_no}: {len(row)} fields, expected {width}")
        key = tuple(row)
        if key in seen_rows:
            anomalies.append(f"row {line_no}: exact duplicate row")
        seen_rows.add(key)
        first = row[0].strip() if row else ""
        if not first:
            anomalies.append(f"row {line_no}: empty id field")
        elif first.upper() != "TOTAL":
            id_is_txn = "txn" in header[0].lower() or "transaction" in header[0].lower()
            pair = (first, row[1] if len(row) > 1 else "")
            if id_is_txn and first in seen_ids:
                anomalies.append(f"row {line_no}: duplicate id: {first}")
            if pair in seen_ids and not id_is_txn:
                anomalies.append(f"row {line_no}: duplicate id+timestamp: {first} {pair[1]}")
            seen_ids.add(first)
            seen_ids.add(pair)
        for i, cell in enumerate(row):
            c = cell.strip()
            if c in SENTINELS:
                anomalies.append(f"row {line_no}: sentinel value {c} in column {header[i] if i < width else i}")
            if i < width and ("pct" in header[i].lower() or "percent" in header[i].lower()):
                try:
                    v = float(c)
                    if not 0 <= v <= 100:
                        anomalies.append(f"row {line_no}: percentage out of range: {c}")
                except ValueError:
                    if c:
                        anomalies.append(f"row {line_no}: non-numeric percentage: {c!r}")
        if amount_idx is not None and first.upper() != "TOTAL":
            try:
                amount_sum += float(row[amount_idx])
            except (ValueError, IndexError):
                pass
        if first.upper() == "TOTAL" and amount_idx is not None:
            try:
                stated = float(row[amount_idx])
                if abs(stated - amount_sum) > 0.01:
                    anomalies.append(
                        f"stated TOTAL {stated} does not match sum of amounts {round(amount_sum, 2)}")
            except (ValueError, IndexError):
                anomalies.append("TOTAL row has a non-numeric amount")
    return anomalies
