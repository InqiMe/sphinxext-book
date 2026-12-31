"""Check what nobody would notice in the GitHub workflows until it goes wrong.

Every line with ``uses:`` pins an action to a commit and names its version. Every workflow asks for read rights at its top level,
and each job has exactly the rights listed here. The jobs that share the tests run every file of them. The other commands of the
checks are those in CONTRIBUTING.md, apart from the installs. The checks start for a pull request and for ``main``, and the release
for a version tag alone. In the release workflow, ``pypi`` needs ``check`` and stands in its environment, the tag has to be the
version of the built files, and every download of an artifact names the ID that the build gave it. The job that tries the built
package sets the variable that its test reads.
"""

import os
import re
import subprocess
import tomllib
from pathlib import Path

import pytest
import yaml
from test_installed_package import VARIABLE

ROOT = Path(__file__).parents[1]
FOLDER = ROOT / ".github" / "workflows"
WORKFLOWS = {path.name: yaml.safe_load(path.read_text(encoding="utf-8")) for path in sorted(FOLDER.glob("*.y*ml"))}
# A tag can be moved to other code, so only a full commit says what runs. The comment is what a reader and Dependabot take the
# version from.
PINNED = re.compile(r"\s*(?:- )?uses: [\w.-]+/[\w./-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+")
# A job's own `permissions` replace the workflow's. None is a job without the key, which keeps the read rights of the top level.
JOB_RIGHTS = {
    "checks.yml": {"checks": None, "package": None},
    "release.yml": {"build": None, "check": None, "pypi": {"id-token": "write"}, "github-release": {"contents": "write"}},
}
SHARED = "${{ matrix.tests }}"


def commands(workflow, job):
    """Return what the steps of a job run."""
    return [step["run"] for step in WORKFLOWS[workflow]["jobs"][job]["steps"] if "run" in step]


def test_every_action_is_pinned_to_a_commit():
    lines = [line for name in WORKFLOWS for line in (FOLDER / name).read_text(encoding="utf-8").splitlines() if "uses:" in line]
    assert lines
    assert [line for line in lines if not PINNED.fullmatch(line)] == []


def test_each_job_has_exactly_the_rights_listed_here():
    # Without the top-level key, a job with none of its own gets the repository's default rights, which can include writing.
    assert {name: workflow.get("permissions") for name, workflow in WORKFLOWS.items()} == dict.fromkeys(JOB_RIGHTS, {"contents": "read"})
    assert {name: {job: body.get("permissions") for job, body in workflow["jobs"].items()} for name, workflow in WORKFLOWS.items()} == JOB_RIGHTS


@pytest.mark.parametrize(("workflow", "job"), [("checks.yml", "checks"), ("release.yml", "check")])
def test_the_jobs_that_share_the_tests_run_all_of_them(workflow, job):
    shares = WORKFLOWS[workflow]["jobs"][job]["strategy"]["matrix"]["tests"]
    named = [name for share in shares for name in share.split()]
    assert sorted(named) == sorted(f"tests/{path.name}" for path in (ROOT / "tests").glob("test_*.py"))
    assert [command for command in commands(workflow, job) if f"pytest -q {SHARED}" in command]


def test_the_checks_run_the_documented_commands():
    contributing = (ROOT / "CONTRIBUTING.md").read_text(encoding="utf-8")
    [section] = re.findall(r"^## Running the tests\n(.*?)(?=^## |\Z)", contributing, re.M | re.S)
    documented = [*re.findall(r"^```bash\n(.*?)\n```$", section, re.M | re.S), *re.findall(r"`(ruff [^`]+|mypy)`", section)]
    run = [command.replace(SHARED, "tests") for command in commands("checks.yml", "checks")]
    assert [command for command in run if "install" not in command] == documented


def test_the_package_job_names_the_variable_that_its_test_reads():
    [step] = [step for step in WORKFLOWS["checks.yml"]["jobs"]["package"]["steps"] if "test_installed_package.py" in step.get("run", "")]
    # Under any other name, the test would be skipped and the job would pass without trying anything.
    assert list(step["env"]) == [VARIABLE]


def test_the_upload_waits_for_the_check_and_takes_the_built_files():
    jobs = WORKFLOWS["release.yml"]["jobs"]
    downloads = [step.get("with") for job in jobs.values() for step in job["steps"] if step.get("uses", "").startswith("actions/download-artifact@")]
    assert "check" in jobs["pypi"]["needs"]
    # By name, a job would also take an artifact that had replaced the one from the build.
    assert downloads
    assert downloads == [{"artifact-ids": "${{ needs.build.outputs.artifact-id }}"}] * len(downloads)


def test_the_workflows_start_only_where_they_should():
    """`on` is a word for "true" in YAML, so the triggers stand under that key."""
    # A pull request from outside would run with the rights of this repository under pull_request_target.
    assert WORKFLOWS["checks.yml"][True] == {"push": {"branches": ["main"]}, "pull_request": None}
    assert WORKFLOWS["release.yml"][True] == {"push": {"tags": ["v*"]}}


def test_the_checks_run_on_every_version_of_python_that_the_package_names():
    classifiers = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["classifiers"]
    named = re.findall(r"Python :: (3\.\d+)", "\n".join(classifiers))
    assert WORKFLOWS["checks.yml"]["jobs"]["checks"]["strategy"]["matrix"]["python-version"] == named


def test_the_upload_stands_behind_the_environment_and_the_built_version(tmp_path):
    jobs = WORKFLOWS["release.yml"]["jobs"]
    # The environment holds the approval, and PyPI's trusted publisher names it.
    assert jobs["pypi"]["environment"] == "pypi"
    # Another run could have put files into a cache.
    setups = [step["with"] for job in jobs.values() for step in job["steps"] if step.get("uses", "").startswith("astral-sh/setup-uv@")]
    assert [setup.get("enable-cache") for setup in setups] == [False] * len(setups)
    [step] = [step for step in jobs["build"]["steps"] if step.get("name") == "Compare the tag with the version"]
    assert step["env"] == {"TAG": "${{ github.ref_name }}"}
    (tmp_path / "dist").mkdir()
    for name in ("sphinxext_book-0.1.0-py3-none-any.whl", "sphinxext_book-0.1.0.tar.gz"):
        (tmp_path / "dist" / name).touch()
    passed = {
        tag: subprocess.run(["bash", "-e", "-c", step["run"]], cwd=tmp_path, env={**os.environ, "TAG": tag}, capture_output=True, check=False).returncode == 0
        for tag in ("v0.1.0", "v0.1.1", "v0.1", "v0.1.0rc1", "main")
    }
    assert passed == {"v0.1.0": True, "v0.1.1": False, "v0.1": False, "v0.1.0rc1": False, "main": False}
    # Every other job waits for the one that compares them.
    assert all("build" in job["needs"] for name, job in jobs.items() if name != "build")
