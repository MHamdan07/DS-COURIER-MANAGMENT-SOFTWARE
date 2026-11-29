import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from django.conf import settings


class IntegrationConfigError(Exception):
    """
    Raised when an integration configuration JSON file is missing required fields,
    malformed, or invalid.
    """

    def __init__(self, message: str, file_path: Path | str | None = None, field_name: str | None = None):
        self.file_path = file_path
        self.field_name = field_name
        detail = message
        if file_path:
            detail = f"In file '{file_path}': {detail}"
        if field_name:
            detail = f"{detail} (field: '{field_name}')"
        super().__init__(detail)


@dataclass
class OutboundAuthConfig:
    type: str = "none"  # none, api_key_header, bearer, basic, oauth2_client_credentials
    header_name: str | None = None
    token_env: str | None = None
    key_env: str | None = None
    username_env: str | None = None
    password_env: str | None = None
    token_url: str | None = None
    client_id_env: str | None = None
    client_secret_env: str | None = None
    scope: str | None = None


@dataclass
class InboundAuthConfig:
    type: str = "api_key_header"  # none, api_key_header
    header_name: str = "X-API-Key"
    secret_env: str = ""
    signature_header: str | None = None
    signature_secret_env: str | None = None
    ip_allowlist: list[str] = field(default_factory=list)


@dataclass
class FieldMapping:
    path: str | None = None
    transform: str | None = None  # to_decimal, to_int, to_bool, datetime, multiply, constant, default
    true_values: list[Any] | None = None
    format: str | None = None  # iso, epoch_s, epoch_ms, or strptime pattern
    timezone: str = "UTC"
    factor: float | None = None
    value: Any = None
    default: Any = None
    required: bool = False


@dataclass
class MappingConfig:
    records_path: str | None = None
    fields: dict[str, FieldMapping] = field(default_factory=dict)


@dataclass
class OutboundTemplateConfig:
    template: str | dict = ""
    response_mapping: dict[str, Any] = field(default_factory=dict)


@dataclass
class IntegrationConfig:
    company_code: str
    system: str  # tracker, fuel, oracle
    enabled: bool = True
    mode: str = "push"  # push, pull, bridge
    inbound_auth: InboundAuthConfig | None = None
    outbound_auth: OutboundAuthConfig | None = None
    pull_url: str | None = None
    pull_interval_minutes: int = 5
    next_page_path: str | None = None
    push_url: str | None = None
    push_interval_minutes: int = 15
    mapping: MappingConfig | None = None
    template: OutboundTemplateConfig | None = None
    raw_config: dict[str, Any] = field(default_factory=dict)
    file_path: Path | None = None


def get_config_dir() -> Path:
    """
    Returns the root directory holding integration configs.
    Defaults to backend/integration_configs or INTEGRATION_CONFIG_DIR env var.
    """
    cfg_dir = os.environ.get("INTEGRATION_CONFIG_DIR")
    if cfg_dir:
        return Path(cfg_dir).resolve()
    if hasattr(settings, "INTEGRATION_CONFIG_DIR"):
        return Path(settings.INTEGRATION_CONFIG_DIR).resolve()
    return (Path(settings.BASE_DIR) / "integration_configs").resolve()


def _parse_field_mapping(name: str, rule: dict | Any, file_path: Path) -> FieldMapping:
    if not isinstance(rule, dict):
        raise IntegrationConfigError(
            f"Field mapping for '{name}' must be an object",
            file_path=file_path,
            field_name=f"mapping.fields.{name}",
        )
    return FieldMapping(
        path=rule.get("path"),
        transform=rule.get("transform"),
        true_values=rule.get("true_values"),
        format=rule.get("format"),
        timezone=rule.get("timezone", "UTC"),
        factor=rule.get("factor"),
        value=rule.get("value"),
        default=rule.get("default"),
        required=bool(rule.get("required", False)),
    )


def load_integration_config(company_code: str, system: str) -> IntegrationConfig | None:
    """
    Loads and validates the integration config file for the given company and system.
    Returns None if the file does not exist (meaning integration is disabled).
    Raises IntegrationConfigError if the file exists but has invalid syntax or schema.
    """
    config_dir = get_config_dir()
    file_path = config_dir / company_code / f"{system}.json"

    if not file_path.exists() or not file_path.is_file():
        return None

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        raise IntegrationConfigError(f"Invalid JSON: {exc}", file_path=file_path)
    except Exception as exc:
        raise IntegrationConfigError(f"Failed to read file: {exc}", file_path=file_path)

    if not isinstance(data, dict):
        raise IntegrationConfigError("Top-level JSON structure must be an object", file_path=file_path)

    enabled = bool(data.get("enabled", True))
    mode = data.get("mode", "push")
    valid_modes = {"push", "pull", "bridge"}
    if mode not in valid_modes:
        raise IntegrationConfigError(
            f"Invalid mode '{mode}'. Must be one of {valid_modes}",
            file_path=file_path,
            field_name="mode",
        )

    # Inbound Auth
    inbound_auth = None
    if "inbound_auth" in data:
        in_raw = data["inbound_auth"]
        if not isinstance(in_raw, dict):
            raise IntegrationConfigError("inbound_auth must be an object", file_path=file_path, field_name="inbound_auth")
        auth_type = in_raw.get("type", "api_key_header")
        if auth_type not in ("none", "api_key_header"):
            raise IntegrationConfigError(
                f"Unsupported inbound auth type '{auth_type}'. Must be 'none' or 'api_key_header'",
                file_path=file_path,
                field_name="inbound_auth.type",
            )
        inbound_auth = InboundAuthConfig(
            type=auth_type,
            header_name=in_raw.get("header_name", "X-API-Key"),
            secret_env=in_raw.get("secret_env", ""),
            signature_header=in_raw.get("signature_header"),
            signature_secret_env=in_raw.get("signature_secret_env"),
            ip_allowlist=in_raw.get("ip_allowlist", []) or [],
        )
        if auth_type == "api_key_header" and not inbound_auth.secret_env:
            raise IntegrationConfigError(
                "secret_env is required for inbound api_key_header auth",
                file_path=file_path,
                field_name="inbound_auth.secret_env",
            )

    # Outbound Auth
    outbound_auth = None
    if "outbound_auth" in data:
        out_raw = data["outbound_auth"]
        if not isinstance(out_raw, dict):
            raise IntegrationConfigError("outbound_auth must be an object", file_path=file_path, field_name="outbound_auth")
        out_type = out_raw.get("type", "none")
        valid_out_types = {"none", "api_key_header", "bearer", "basic", "oauth2_client_credentials"}
        if out_type not in valid_out_types:
            raise IntegrationConfigError(
                f"Unsupported outbound auth type '{out_type}'. Must be one of {valid_out_types}",
                file_path=file_path,
                field_name="outbound_auth.type",
            )
        outbound_auth = OutboundAuthConfig(
            type=out_type,
            header_name=out_raw.get("header_name"),
            token_env=out_raw.get("token_env"),
            key_env=out_raw.get("key_env"),
            username_env=out_raw.get("username_env"),
            password_env=out_raw.get("password_env"),
            token_url=out_raw.get("token_url"),
            client_id_env=out_raw.get("client_id_env"),
            client_secret_env=out_raw.get("client_secret_env"),
            scope=out_raw.get("scope"),
        )

    # Mapping
    mapping = None
    if "mapping" in data:
        map_raw = data["mapping"]
        if not isinstance(map_raw, dict):
            raise IntegrationConfigError("mapping must be an object", file_path=file_path, field_name="mapping")
        raw_fields = map_raw.get("fields", {})
        if not isinstance(raw_fields, dict):
            raise IntegrationConfigError("mapping.fields must be an object", file_path=file_path, field_name="mapping.fields")

        parsed_fields = {
            fname: _parse_field_mapping(fname, frule, file_path)
            for fname, frule in raw_fields.items()
        }
        mapping = MappingConfig(
            records_path=map_raw.get("records_path"),
            fields=parsed_fields,
        )

    # Template
    template = None
    if "template" in data:
        tpl_raw = data["template"]
        if isinstance(tpl_raw, dict):
            template = OutboundTemplateConfig(
                template=tpl_raw.get("template", ""),
                response_mapping=tpl_raw.get("response_mapping", {}),
            )
        elif isinstance(tpl_raw, str):
            template = OutboundTemplateConfig(
                template=tpl_raw,
                response_mapping=data.get("response_mapping", {}),
            )

    return IntegrationConfig(
        company_code=company_code,
        system=system,
        enabled=enabled,
        mode=mode,
        inbound_auth=inbound_auth,
        outbound_auth=outbound_auth,
        pull_url=data.get("pull_url"),
        pull_interval_minutes=int(data.get("pull_interval_minutes", 5)),
        next_page_path=data.get("next_page_path"),
        push_url=data.get("push_url"),
        push_interval_minutes=int(data.get("push_interval_minutes", 15)),
        mapping=mapping,
        template=template,
        raw_config=data,
        file_path=file_path,
    )


def list_configured_companies(system: str | None = None) -> list[str]:
    """
    Returns a list of company codes that have an integration config directory,
    optionally filtering for those that have a config file for the specified system.
    """
    config_dir = get_config_dir()
    if not config_dir.exists() or not config_dir.is_dir():
        return []

    companies = []
    for item in sorted(config_dir.iterdir()):
        if item.is_dir() and item.name != "examples":
            if system:
                if (item / f"{system}.json").is_file():
                    companies.append(item.name)
            else:
                companies.append(item.name)
    return companies
