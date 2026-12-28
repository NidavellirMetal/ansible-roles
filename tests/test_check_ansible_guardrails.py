"""The guardrail check reads YAML, so a comment or a longer role name cannot satisfy it."""

import contextlib
import importlib.util
import io
import pathlib
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
THRESHOLDS = """\
ansible_core_min: "2.20"
ansible_lint_profile: production
ansible_lint_strict: true
idempotence_runs: 2
supported_platforms: [ubuntu-26.04, sles-16, debian-13]
"""
META = "galaxy_info:\n  min_ansible_version: '2.20'\ndependencies: []\n"


def load():
    path = ROOT / "scripts" / "check-ansible-guardrails.py"
    spec = importlib.util.spec_from_file_location("check_ansible_guardrails", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GuardrailCheckTest(unittest.TestCase):
    def setUp(self):
        self.mod = load()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        self.write("docs/guardrails/ansible/profile.thresholds.yml", THRESHOLDS)
        self.write(".ansible-lint", "profile: production\nstrict: true\nexclude_paths: [docs/]\n")
        self.write("requirements.yml", "collections:\n  - {name: a.b, version: 1.0.0}\n")
        self.write("ansible.cfg", "[defaults]\ncallback_result_format = yaml\n[privilege_escalation]\nbecome = false\n")
        for role in self.mod.ROLES:
            self.write(f"roles/{role}/README.md", "x\n")
            self.write(f"roles/{role}/tasks/main.yml", "---\n")
            self.write(f"roles/{role}/meta/argument_specs.yml", "---\n")
            self.write(f"roles/{role}/meta/main.yml", META)
        for platform, scenarios in self.mod.SCENARIOS.items():
            for scenario in scenarios:
                name = f"{platform}-{scenario.split('-', 1)[1]}"
                self.write(
                    f"molecule/{scenario}/molecule.yml",
                    f"platforms: [{{name: {name}}}]\nscenario: {{test_sequence: [converge, idempotence]}}\n",
                )
                self.converge(scenario, self.mod.ROLES)
        patcher = mock.patch.object(self.mod, "ansible_core_version", return_value="2.22.0")
        self.version = patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def converge(self, scenario, roles):
        tasks = "".join(f"    - ansible.builtin.import_role: {{name: {role}}}\n" for role in roles)
        self.write(f"molecule/{scenario}/converge.yml", f"- hosts: all\n  tasks:\n{tasks or '    []'}")

    def errors(self):
        return "\n".join(self.mod.check(self.root))

    def assert_error(self, text):
        self.assertIn(text, self.errors())

    def test_a_complete_repository_passes(self):
        self.assertEqual(self.errors(), "")

    def test_docker_daemon_does_not_count_as_docker(self):
        for scenario in self.mod.SCENARIOS["sles-16"]:
            self.converge(scenario, [role for role in self.mod.ROLES if role != "docker"])
        self.assert_error("sles-16 scenarios do not converge roles: ['docker']")

    def test_roles_are_found_in_every_place_a_play_can_name_them(self):
        play = {
            "roles": ["users", {"role": "docker"}, {"name": "git_core"}],
            "pre_tasks": [{"block": [{"include_role": {"name": "permissions"}}], "rescue": None}],
            "tasks": [{"debug": {"name": "docker_daemon"}}],
        }
        self.assertEqual(self.mod.converged_roles([play]), {"users", "docker", "git_core", "permissions"})
        self.assertEqual(self.mod.converged_roles(None), set())

    def test_dependencies_in_a_comment_do_not_count(self):
        meta = META.replace("dependencies: []", "# dependencies: []\ndependencies: [docker]")
        self.write("roles/users/meta/main.yml", meta)
        self.assert_error("users must keep dependencies: []")

    def test_a_pre_release_version_can_be_compared(self):
        self.assertEqual(self.mod.version_tuple("2.22.0rc1"), (2, 22, 0))
        self.assertEqual(self.mod.version_tuple("dev"), ())
        self.version.return_value = "2.19.0rc1"
        self.assert_error("ansible-core 2.19.0rc1 is below ansible_core_min 2.20")

    def test_the_removed_yaml_callback_is_refused(self):
        self.write("ansible.cfg", "[defaults]\nstdout_callback = yaml\n")
        self.assert_error("stdout_callback = yaml")

    def test_become_for_every_play_is_refused(self):
        self.write("ansible.cfg", "[privilege_escalation]\nbecome = True\n")
        self.assert_error("become = true")

    def test_missing_thresholds_stop_the_check(self):
        path = self.root / "docs/guardrails/ansible/profile.thresholds.yml"
        path.write_text("ansible_core_min: ''\n")
        self.assert_error("thresholds missing keys")
        path.unlink()
        self.assert_error("missing thresholds")

    def test_weak_thresholds_and_lint_settings(self):
        self.write(
            "docs/guardrails/ansible/profile.thresholds.yml",
            THRESHOLDS.replace("runs: 2", "runs: 1").replace("strict: true", "strict: false"),
        )
        self.write(".ansible-lint", "profile: basic\nexclude_paths: [./roles/docker, playbooks/]\n")
        text = self.errors()
        for part in (
            "idempotence_runs must be at least 2",
            "ansible_lint_strict must be true",
            "must set profile: production",
            "must set strict: true",
            "must not exclude playbooks or roles (./roles/docker)",
            "must not exclude playbooks or roles (playbooks/)",
        ):
            self.assertIn(part, text)

    def test_unpinned_collections(self):
        self.write("requirements.yml", "collections: [{name: a.b}]\n")
        self.assert_error("unpinned collection entry")
        self.write("requirements.yml", "collections: []\n")
        self.assert_error("must pin collection name and version")

    def test_incomplete_roles(self):
        (self.root / "roles/users/README.md").unlink()
        self.write("roles/docker/meta/main.yml", "galaxy_info: {min_ansible_version: '2.9'}\ndependencies: []\n")
        text = self.errors()
        self.assertIn("users missing README.md", text)
        self.assertIn("docker min_ansible_version 2.9 is below", text)

    def test_scenarios(self):
        self.write("docs/guardrails/ansible/profile.thresholds.yml", THRESHOLDS.replace("sles-16, ", ""))
        scenario = "platforms: [{name: x}]\nscenario: {test_sequence: [converge]}\n"
        self.write("molecule/ubuntu-docker/molecule.yml", scenario)
        (self.root / "molecule/ubuntu-accounts/molecule.yml").unlink()
        text = self.errors()
        for part in (
            "supported_platforms missing sles-16",
            "ubuntu-docker platform name must be ubuntu-26.04-docker",
            "ubuntu-docker has 1 converges",
            "missing molecule scenario ubuntu-accounts",
        ):
            self.assertIn(part, text)

    def test_ansible_must_be_on_path(self):
        self.version.return_value = None
        self.assert_error("ansible is not on PATH")

    def test_exit_codes(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(self.mod.main(self.root), 0)
            (self.root / "roles/users/README.md").unlink()
            self.assertEqual(self.mod.main(self.root), 1)
        self.assertIn("thresholds ok (ansible-core 2.22.0)", out.getvalue())
        self.assertIn("users missing README.md", err.getvalue())


class AnsibleVersionTest(unittest.TestCase):
    def setUp(self):
        self.mod = load()

    def test_version_is_read_from_the_program(self):
        with (
            mock.patch.object(self.mod.shutil, "which", return_value="/bin/ansible"),
            mock.patch.object(self.mod.subprocess, "check_output", return_value="ansible [core 2.22.0rc1]\n") as run,
        ):
            self.assertEqual(self.mod.ansible_core_version(), "2.22.0rc1")
            run.return_value = "something else"
            self.assertIsNone(self.mod.ansible_core_version())

    def test_no_program(self):
        with mock.patch.object(self.mod.shutil, "which", return_value=None):
            self.assertIsNone(self.mod.ansible_core_version())


if __name__ == "__main__":
    unittest.main()
