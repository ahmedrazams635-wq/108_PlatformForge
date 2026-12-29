import ast
import json
import shutil
import subprocess

import pytest
import yaml

from app.core.config import get_settings
from app.core.errors import Invalid
from app.services import templates

ALL = templates.load_templates(get_settings().templates_dir)


def build(template_id, tmp_path):
    template = ALL[template_id]
    params = templates.validate_parameters(template, {})
    values = {
        **params,
        "name": "demo-app",
        "owner": "payments",
        "description": "demo",
        "port": template.port,
    }
    out = tmp_path / "out"
    return out, templates.render(template, values, out, get_settings().chart_dir)


def test_three_templates_exist():
    assert set(ALL) == {"python-fastapi", "node-service", "web-frontend"}


@pytest.mark.parametrize("template_id", sorted(ALL))
def test_generated_project_is_complete_and_parses(template_id, tmp_path):
    out, files = build(template_id, tmp_path)
    for required in (
        "Dockerfile",
        "README.md",
        ".env.example",
        ".github/workflows/ci.yml",
        "catalog-info.yaml",
        "deploy/chart/Chart.yaml",
    ):
        assert required in files
    assert any("test" in f for f in files)
    for name in files:
        text = (out / name).read_text()
        if not name.startswith("deploy/chart/"):
            assert "values." not in text, name
        if name.endswith(".py"):
            ast.parse(text)
        if name.endswith(".json"):
            json.loads(text)
        if name.endswith((".yml", ".yaml")) and "chart/templates" not in name:
            list(yaml.safe_load_all(text))
    assert "${{ github.sha }}" in (out / ".github/workflows/ci.yml").read_text()


@pytest.mark.parametrize(
    "template_id,command",
    [
        ("python-fastapi", ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]),
        ("node-service", ["node", "--test"]),
        ("web-frontend", ["node", "--test"]),
    ],
)
def test_generated_project_tests_pass(template_id, command, tmp_path):
    if not shutil.which(command[0]):
        pytest.skip(f"{command[0]} is not installed")
    out, _ = build(template_id, tmp_path)
    result = subprocess.run(command, cwd=out, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("name", ["A", "../etc", "x", "bad--name", "-a", "kube-system", "a" * 41])
def test_unsafe_names_are_rejected(name):
    with pytest.raises(Invalid):
        templates.validate_name(name)


def test_parameters_are_validated():
    template = ALL["python-fastapi"]
    for bad in ({"unknown": 1}, {"log_level": "LOUD"}, {"log_level": 3}):
        with pytest.raises(Invalid):
            templates.validate_parameters(template, bad)
