import datetime
from decimal import Decimal, InvalidOperation
from typing import Any
import zoneinfo

from django.utils import dateparse
from core.integrations.config import FieldMapping, MappingConfig


def extract_by_dot_path(data: Any, path: str | None) -> Any:
    """
    Extracts a value from nested dicts/lists using dot notation.
    E.g. "device.id" -> data["device"]["id"]
         "readings.0.value" -> data["readings"][0]["value"]
    """
    if not path or data is None:
        return data

    parts = path.split(".")
    curr = data

    for part in parts:
        if curr is None:
            return None
        if isinstance(curr, dict):
            curr = curr.get(part)
        elif isinstance(curr, (list, tuple)):
            try:
                idx = int(part)
                curr = curr[idx] if 0 <= idx < len(curr) else None
            except ValueError:
                return None
        else:
            return None

    return curr


def apply_transform(val: Any, rule: FieldMapping) -> Any:
    """
    Applies configured transformation rules to a single field value.
    """
    if rule.transform == "constant":
        return rule.value

    # If value is empty or None, return default if specified
    if val is None or val == "":
        if rule.default is not None:
            return rule.default
        return None

    t = rule.transform
    if not t:
        return val

    if t == "to_decimal":
        try:
            return Decimal(str(val).strip())
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError(f"Cannot convert '{val}' to Decimal: {exc}")

    elif t == "to_int":
        try:
            return int(float(str(val).strip()))
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Cannot convert '{val}' to integer: {exc}")

    elif t == "to_bool":
        true_values = rule.true_values or [True, "true", "True", "1", 1, "yes", "Y"]
        if isinstance(val, str):
            val_clean = val.strip().lower()
            return val_clean in [str(tv).lower() for tv in true_values]
        return val in true_values

    elif t == "datetime":
        fmt = (rule.format or "iso").strip().lower()
        dt: datetime.datetime | None = None

        if fmt == "epoch_s":
            try:
                dt = datetime.datetime.fromtimestamp(float(val), tz=datetime.timezone.utc)
            except Exception as exc:
                raise ValueError(f"Invalid epoch seconds '{val}': {exc}")

        elif fmt == "epoch_ms":
            try:
                dt = datetime.datetime.fromtimestamp(float(val) / 1000.0, tz=datetime.timezone.utc)
            except Exception as exc:
                raise ValueError(f"Invalid epoch milliseconds '{val}': {exc}")

        elif fmt == "iso":
            dt = dateparse.parse_datetime(str(val))
            if dt is None:
                # Try date-only parse
                d = dateparse.parse_date(str(val))
                if d is not None:
                    dt = datetime.datetime.combine(d, datetime.time.min, tzinfo=datetime.timezone.utc)
                else:
                    raise ValueError(f"Could not parse ISO datetime string: '{val}'")
        else:
            # Custom strptime pattern
            try:
                dt = datetime.datetime.strptime(str(val), rule.format)
            except Exception as exc:
                raise ValueError(f"Failed parsing datetime with format '{rule.format}': {exc}")

        # Ensure timezone awareness and convert to UTC
        if dt.tzinfo is None:
            tz_str = rule.timezone or "UTC"
            try:
                source_tz = zoneinfo.ZoneInfo(tz_str)
            except Exception:
                source_tz = datetime.timezone.utc
            dt = dt.replace(tzinfo=source_tz)

        return dt.astimezone(datetime.timezone.utc)

    elif t == "multiply":
        try:
            factor = Decimal(str(rule.factor if rule.factor is not None else 1))
            return Decimal(str(val).strip()) * factor
        except Exception as exc:
            raise ValueError(f"Cannot multiply '{val}' with factor {rule.factor}: {exc}")

    elif t == "default":
        return val if val is not None and val != "" else rule.default

    return val


def map_record(raw_record: dict, config: MappingConfig) -> tuple[dict | None, str | None]:
    """
    Transforms a single raw dictionary record according to mapping fields.
    Returns (mapped_dict, None) on success, or (None, rejection_reason) on failure.
    """
    if not isinstance(raw_record, dict):
        return None, f"Record is not a JSON object: {type(raw_record)}"

    out: dict[str, Any] = {}

    for target_key, rule in config.fields.items():
        if rule.transform == "constant":
            out[target_key] = rule.value
            continue

        raw_val = extract_by_dot_path(raw_record, rule.path)

        if raw_val is None or raw_val == "":
            if rule.default is not None:
                raw_val = rule.default

        if raw_val is None or raw_val == "":
            if rule.required:
                return None, f"Missing required field '{target_key}' (path: '{rule.path}')"
            continue

        try:
            transformed = apply_transform(raw_val, rule)
            out[target_key] = transformed
        except Exception as exc:
            if rule.required:
                return None, f"Failed transforming required field '{target_key}': {exc}"
            # If optional field fails transform, omit or keep default
            if rule.default is not None:
                out[target_key] = rule.default

    return out, None


def map_records(payload: Any, config: MappingConfig | None) -> tuple[list[dict], list[dict]]:
    """
    Extracts a list of records from payload and maps each record.
    Returns (accepted_records, rejected_records).
    """
    if config is None or not config.fields:
        # Pass through records as-is
        if isinstance(payload, list):
            return payload, []
        if isinstance(payload, dict):
            return [payload], []
        return [], [{"record": payload, "reason": "Payload is neither list nor dict"}]

    if config.records_path:
        raw_items = extract_by_dot_path(payload, config.records_path)
    else:
        raw_items = payload

    if raw_items is None:
        return [], [{"record": payload, "reason": f"Path '{config.records_path}' not found in payload"}]

    if isinstance(raw_items, dict):
        raw_items = [raw_items]
    elif not isinstance(raw_items, list):
        return [], [{"record": raw_items, "reason": "Extracted records target is not a list"}]

    accepted: list[dict] = []
    rejected: list[dict] = []

    for item in raw_items:
        mapped, reason = map_record(item, config)
        if mapped is not None:
            accepted.append(mapped)
        else:
            rejected.append({"record": item, "reason": reason})

    return accepted, rejected
