"""Software template engine.

A template is `template.yaml` plus a `skeleton/` directory. Skeletons use the same
`${{ values.x }}` syntax as the Backstage scaffolder, so one skeleton serves both.
"""

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import yaml
from jinja2 import StrictUndefined, TemplateError
from jinja2.sandbox import SandboxedEnvironment

from app.core.errors import Invalid, NotFound

NAME_PATTERN = r"^[a-z][a-z0-9-]{1,28}[a-z0-9]$"
RESERVED = {"default", "kube-system", "argocd", "vault", "keycloak", "platformforge", "monitoring"}


@dataclass(frozen=True)
class Template:
    id: str
    title: str
    description: str
    version: str
    port: int
    parameters: dict
    path: Path


def load_templates(root: Path) -> dict[str, Template]:
    found = {}
    for manifest in sorted(root.glob("*/template.manifest.yaml")):
        data = yaml.safe_load(manifest.read_text())
        found[data["id"]] = Template(path=manifest.parent, **data)
    return found


def get_template(root: Path, template_id: str) -> Template:
    try:
        return load_templates(root)[template_id]
    except KeyError:
        raise NotFound(f"template '{template_id}' does not exist") from None


def validate_name(name: str) -> None:
    if not re.fullmatch(NAME_PATTERN, name) or "--" in name or name in RESERVED:
        raise Invalid(
            "application name must be 3-30 lowercase letters, digits or single hyphens, "
            "start with a letter and not be reserved"
        )


def validate_parameters(template: Template, supplied: dict) -> dict:
    unknown = set(supplied) - set(template.parameters)
    if unknown:
        raise Invalid("unknown parameters", sorted(unknown))
    result = {}
    for key, rule in template.parameters.items():
        value = supplied.get(key, rule.get("default"))
        if value is None:
            raise Invalid(f"parameter '{key}' is required")
        kind = rule["type"]
        expected = {"string": str, "integer": int, "boolean": bool}[kind]
        if type(value) is not expected:
            raise Invalid(f"parameter '{key}' must be a {kind}")
        if "enum" in rule and value not in rule["enum"]:
            raise Invalid(f"parameter '{key}' must be one of {rule['enum']}")
        if kind == "string" and not re.fullmatch(rule.get("pattern", r"[\w .,:/-]{0,200}"), value):
            raise Invalid(f"parameter '{key}' has characters that are not allowed")
        if kind == "integer" and not rule.get("minimum", value) <= value <= rule.get(
            "maximum", value
        ):
            raise Invalid(f"parameter '{key}' is out of range")
        result[key] = value
    return result


def render(template: Template, values: dict, destination: Path, chart_dir: Path) -> list[str]:
    """Render into a new directory. Removes partial output if anything fails."""
    env = SandboxedEnvironment(
        variable_start_string="${{",
        variable_end_string="}}",
        undefined=StrictUndefined,
        keep_trailing_newline=True,
    )
    skeleton = template.path / "skeleton"
    destination.mkdir(parents=True, exist_ok=False)
    written = []
    try:
        for source in sorted(p for p in skeleton.rglob("*") if p.is_file()):
            relative = source.relative_to(skeleton)
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            text = env.from_string(source.read_text()).render(values=values)
            target.write_text(text)
            written.append(relative.as_posix())
        chart_target = destination / "deploy" / "chart"
        shutil.copytree(chart_dir, chart_target)
        written += sorted(
            p.relative_to(destination).as_posix() for p in chart_target.rglob("*") if p.is_file()
        )
    except (TemplateError, OSError, UnicodeError) as exc:
        shutil.rmtree(destination, ignore_errors=True)
        raise Invalid(f"template rendering failed: {exc}") from exc
    return sorted(written)
