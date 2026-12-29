"""Terraform, Helm and executor policy checks that need no cluster."""

import json
import stat
import sys

import hcl2
import pytest
import yaml

from app.core.config import REPO_ROOT, get_settings
from app.services.executors import (
    ALLOWED_RESOURCE_TYPES,
    DryRunExecutor,
    PermanentError,
    Spec,
    TerraformExecutor,
    check_policy,
)

TERRAFORM = REPO_ROOT / "infra" / "terraform"
SPEC = Spec("billing-api", "payments", "development", "billing-api-dev", "small")


@pytest.mark.parametrize("path", sorted(TERRAFORM.rglob("*.tf")), ids=lambda p: p.parent.name)
def test_terraform_is_syntactically_valid_hcl(path):
    hcl2.loads(path.read_text())


def test_modules_wired_into_the_platform_only_use_allowed_resource_types():
    found = set()
    for module in ("namespace", "environment", "network"):
        for block in hcl2.loads((TERRAFORM / "modules" / module / "main.tf").read_text()).get(
            "resource", []
        ):
            found |= {key.strip('"') for key in block}
    assert found == {c["type"] for c in DryRunExecutor().plan(SPEC)["changes"]}
    assert found <= ALLOWED_RESOURCE_TYPES


def test_policy_blocks_unknown_types_and_deletes():
    for change in (
        {"type": "aws_instance", "actions": ["create"], "address": "a"},
        {"type": "kubernetes_namespace_v1", "actions": ["delete"], "address": "b"},
    ):
        with pytest.raises(PermanentError):
            check_policy({"changes": [change]})


def test_chart_refuses_mutable_tags_and_hardens_pods():
    chart = REPO_ROOT / "deploy" / "charts" / "platform-app"
    schema = json.loads((chart / "values.schema.json").read_text())
    assert schema["properties"]["image"]["properties"]["tag"]["not"] == {"const": "latest"}
    assert yaml.safe_load((chart / "values.yaml").read_text())["resources"]["limits"]
    deployment = (chart / "templates" / "deployment.yaml").read_text()
    for setting in (
        "runAsNonRoot: true",
        "readOnlyRootFilesystem: true",
        "allowPrivilegeEscalation: false",
        "drop: [ALL]",
    ):
        assert setting in deployment


FAKE_TERRAFORM = """#!{python}
import json, sys, pathlib
args = sys.argv[2:]
pathlib.Path(__file__).with_suffix(".log").open("a").write(json.dumps(sys.argv[1:]) + "\\n")
if args[0] == "plan":
    out = next(a.split("=", 1)[1] for a in args if a.startswith("-out="))
    pathlib.Path(out).write_text("plan")
if args[0] == "show":
    print(json.dumps({{"resource_changes": [{{"address": "x",
        "type": "kubernetes_namespace_v1", "change": {{"actions": ["create"]}}}}]}}))
"""


def test_terraform_executor_applies_exactly_the_reviewed_plan(tmp_path):
    fake = tmp_path / "terraform"
    fake.write_text(FAKE_TERRAFORM.format(python=sys.executable))
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    settings = get_settings().model_copy(
        update={"terraform_bin": str(fake), "terraform_state_dir": tmp_path / "state"}
    )
    executor = TerraformExecutor(settings)
    plan = executor.plan(SPEC)
    check_policy(plan)
    executor.apply(SPEC, plan)
    calls = [json.loads(line) for line in (tmp_path / "terraform.log").read_text().splitlines()]
    assert [c[1] for c in calls] == ["init", "plan", "show", "apply"]
    assert calls[-1][-1].endswith("billing-api-dev/plan.bin")

    (tmp_path / "state" / "billing-api-dev" / "plan.bin").write_text("tampered")
    with pytest.raises(PermanentError):
        executor.apply(SPEC, plan)
