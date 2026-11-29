import json
import re
from typing import Any

from core.integrations.mapper import extract_by_dot_path


def _format_json_value(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    # Return JSON string escaped (without surrounding quotes for inline string substitution)
    s = json.dumps(str(val))
    return s[1:-1]


def render_outbound_template(
    template_def: str | dict,
    header: dict[str, Any],
    lines: list[dict[str, Any]] | None = None,
) -> dict:
    """
    Renders an outbound JSON template with {{field}} placeholders and
    {{#lines}}...{{/lines}} repeated line item blocks in pure Python.
    Returns parsed dictionary.
    """
    if isinstance(template_def, dict):
        raw_tpl = json.dumps(template_def)
    else:
        raw_tpl = str(template_def)

    lines_data = lines or header.get("lines") or []

    # 1. Process repeated {{#lines}}...{{/lines}} blocks
    def _replace_lines_block(match: re.Match) -> str:
        block_content = match.group(1).strip()
        rendered_items = []
        for line in lines_data:
            item_str = block_content
            for k, v in line.items():
                pattern = r"\{\{\s*" + re.escape(k) + r"\s*\}\}"
                item_str = re.sub(pattern, lambda _: _format_json_value(v), item_str)
            rendered_items.append(item_str)
        return ",\n".join(rendered_items)

    processed_tpl = re.sub(
        r"\{\{#lines\}\}(.*?)\{\{/lines\}\}",
        _replace_lines_block,
        raw_tpl,
        flags=re.DOTALL,
    )

    # 2. Process top-level {{field}} placeholders from header
    for k, v in header.items():
        if k == "lines":
            continue
        pattern = r"\{\{\s*" + re.escape(k) + r"\s*\}\}"
        processed_tpl = re.sub(pattern, lambda _: _format_json_value(v), processed_tpl)

    # 3. Clean any remaining unmapped placeholders with null or empty
    processed_tpl = re.sub(r"\"\{\{\s*[a-zA-Z0-9_\.]+\s*\}\}\"", "null", processed_tpl)
    processed_tpl = re.sub(r"\{\{\s*[a-zA-Z0-9_\.]+\s*\}\}", "null", processed_tpl)

    try:
        return json.loads(processed_tpl)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Rendered template is not valid JSON: {exc}\nRendered string:\n{processed_tpl}")


def parse_outbound_response(
    response_data: Any,
    response_mapping: dict[str, Any],
) -> tuple[bool, str | None, str | None]:
    """
    Parses provider response against configured response_mapping.
    Returns: (is_success: bool, batch_ref: str | None, error_message: str | None)
    """
    if not isinstance(response_data, dict):
        return False, None, f"Response is not a JSON object: {type(response_data)}"

    success_path = response_mapping.get("success_path", "status")
    success_val = response_mapping.get("success_value", "SUCCESS")

    actual_status = extract_by_dot_path(response_data, success_path)

    if isinstance(success_val, bool):
        is_success = bool(actual_status) == success_val
    elif isinstance(actual_status, str) and isinstance(success_val, str):
        is_success = actual_status.strip().upper() == success_val.strip().upper()
    else:
        is_success = actual_status == success_val

    batch_ref_path = response_mapping.get("batch_ref_path")
    batch_ref = str(extract_by_dot_path(response_data, batch_ref_path)) if batch_ref_path else None

    error_path = response_mapping.get("error_path")
    error_msg = str(extract_by_dot_path(response_data, error_path)) if error_path else None

    if not is_success and not error_msg:
        error_msg = f"Status '{actual_status}' did not match expected success value '{success_val}'"

    return is_success, batch_ref, error_msg
