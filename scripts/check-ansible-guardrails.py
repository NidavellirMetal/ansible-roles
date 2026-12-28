#!/usr/bin/env python3
"""Fail closed when the repo drifts from docs/guardrails/ansible/profile.thresholds.yml."""

from __future__ import annotations

import configparser
import pathlib
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
ROLES = ("docker", "docker_daemon", "users", "permissions", "group_membership", "git_core")
SCENARIOS = {
    "ubuntu-26.04": ("ubuntu-accounts", "ubuntu-docker", "ubuntu-docker-daemon"),
    "sles-16": ("sles-accounts", "sles-docker", "sles-docker-daemon"),
}
REQUIRED = ("ansible_core_min", "ansible_lint_profile", "idempotence_runs", "supported_platforms")
MIN_CONVERGES = 2
ROLE_FILES = ("README.md", "meta/main.yml", "meta/argument_specs.yml", "tasks/main.yml")
ROLE_MODULES = ("import_role", "include_role", "ansible.builtin.import_role", "ansible.builtin.include_role")
TASK_LISTS = ("pre_tasks", "tasks", "post_tasks", "handlers", "block", "rescue", "always")


def main(root: pathlib.Path = ROOT) -> int:
    errors = check(root)
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        return 1
    print(f"ansible guardrail thresholds ok (ansible-core {ansible_core_version()})")
    return 0


def check(root: pathlib.Path) -> list[str]:
    path = root / "docs" / "guardrails" / "ansible" / "profile.thresholds.yml"
    if not path.is_file():
        return [f"missing thresholds: {path}"]
    data = read_yaml(path)
    missing = [key for key in REQUIRED if data.get(key) in (None, "", [])]
    if missing:
        return [f"thresholds missing keys: {missing}"]
    return [
        *check_lint(root, data),
        *check_collections(root),
        *check_config(root),
        *check_roles(root, data),
        *check_version(data),
        *check_scenarios(root, data),
    ]


def check_lint(root: pathlib.Path, data: dict) -> Iterator[str]:
    lint = read_yaml(root / ".ansible-lint")
    profile = data["ansible_lint_profile"]
    if int(data["idempotence_runs"]) < MIN_CONVERGES:
        yield "idempotence_runs must be at least 2"
    if data.get("ansible_lint_strict") is not True:
        yield "ansible_lint_strict must be true"
    if lint.get("profile") != profile:
        yield f".ansible-lint must set profile: {profile}"
    if lint.get("strict") is not True:
        yield ".ansible-lint must set strict: true"
    for excluded in lint.get("exclude_paths") or []:
        if pathlib.PurePosixPath(str(excluded).strip()).parts[:1] in (("roles",), ("playbooks",)):
            yield f".ansible-lint must not exclude playbooks or roles ({excluded})"


def check_collections(root: pathlib.Path) -> Iterator[str]:
    collections = read_yaml(root / "requirements.yml").get("collections") or []
    if not collections:
        yield "requirements.yml must pin collection name and version (ANSIBLE-LANG-003)"
    for item in collections:
        if not item.get("name") or not item.get("version"):
            yield f"unpinned collection entry: {item}"


def check_config(root: pathlib.Path) -> Iterator[str]:
    config = configparser.ConfigParser(interpolation=None)
    config.read(root / "ansible.cfg")
    if config.get("privilege_escalation", "become", fallback="false").lower() in ("true", "yes", "1", "on"):
        yield "ansible.cfg must not set become = true (ANSIBLE-SEC-003)"
    if config.get("defaults", "stdout_callback", fallback="") in ("yaml", "community.general.yaml"):
        yield "ansible.cfg must not set stdout_callback = yaml, it stops every play. Use callback_result_format"


def check_roles(root: pathlib.Path, data: dict) -> Iterator[str]:
    floor = version_tuple(str(data["ansible_core_min"]))
    for role in ROLES:
        base = root / "roles" / role
        missing = [name for name in ROLE_FILES if not (base / name).is_file()]
        if missing:
            yield f"{role} missing {', '.join(missing)}"
            continue
        meta = read_yaml(base / "meta" / "main.yml")
        if meta.get("dependencies") != []:
            yield f"{role} must keep dependencies: [] (compose roles from the orchestrator)"
        minimum = str((meta.get("galaxy_info") or {}).get("min_ansible_version") or "")
        if version_tuple(minimum) < floor:
            wanted = data["ansible_core_min"]
            yield f"{role} min_ansible_version {minimum or 'missing'} is below ansible_core_min {wanted}"


def check_version(data: dict) -> Iterator[str]:
    version = ansible_core_version()
    if version is None:
        yield "ansible is not on PATH; cannot enforce ansible_core_min"
    elif version_tuple(version) < version_tuple(str(data["ansible_core_min"])):
        yield f"ansible-core {version} is below ansible_core_min {data['ansible_core_min']}"


def check_scenarios(root: pathlib.Path, data: dict) -> Iterator[str]:
    for platform, scenarios in SCENARIOS.items():
        if platform not in data["supported_platforms"]:
            yield f"supported_platforms missing {platform}"
        seen: set[str] = set()
        for scenario in scenarios:
            folder = root / "molecule" / scenario
            if not (folder / "molecule.yml").is_file():
                yield f"missing molecule scenario {scenario}"
                continue
            settings = read_yaml(folder / "molecule.yml")
            names = [item.get("name") for item in settings.get("platforms", [])]
            # The scenario is part of the name, so scenarios can run at the same time.
            expected = f"{platform}-{scenario.split('-', 1)[1]}"
            if names != [expected]:
                yield f"{scenario} platform name must be {expected}, found {names}"
            sequence = settings.get("scenario", {}).get("test_sequence", [])
            converges = sequence.count("converge") + sequence.count("idempotence")
            if converges < int(data["idempotence_runs"]):
                yield f"{scenario} has {converges} converges; idempotence_runs is {data['idempotence_runs']}"
            seen |= converged_roles(read_yaml(folder / "converge.yml"))
        missing = [role for role in ROLES if role not in seen]
        if missing:
            yield f"{platform} scenarios do not converge roles: {missing}"


def converged_roles(items: list[dict] | None) -> set[str]:
    """Role names that a list of plays or tasks runs."""
    found: set[str] = set()
    for item in items or []:
        for role in item.get("roles") or []:
            found.add(role if isinstance(role, str) else role.get("role") or role.get("name"))
        for module in ROLE_MODULES:
            if module in item:
                found.add(item[module]["name"])
        for key in TASK_LISTS:
            found |= converged_roles(item.get(key))
    return found


def read_yaml(path: pathlib.Path):
    return yaml.safe_load(path.read_text()) or {}


def ansible_core_version() -> str | None:
    ansible = shutil.which("ansible")
    if ansible is None:
        return None
    output = subprocess.check_output([ansible, "--version"], text=True)
    match = re.search(r"core (\d+\.\d+[^\]\s]*)", output)
    return match.group(1) if match else None


def version_tuple(value: str) -> tuple[int, ...]:
    """The numbers of a version. 2.22.0rc1 counts as 2.22.0."""
    match = re.match(r"\d+(\.\d+)*", value)
    return tuple(int(part) for part in match.group().split(".")) if match else ()


if __name__ == "__main__":
    raise SystemExit(main())
