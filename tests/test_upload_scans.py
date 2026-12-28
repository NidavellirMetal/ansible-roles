"""The upload: a refused report fails, and a server that is off does not."""

from __future__ import annotations

import importlib.util
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts/upload-scans.py"
SETTINGS = {
    "DEFECTDOJO_URL": "https://ingest.example.com/",
    "ACTIONS_ID_TOKEN_REQUEST_URL": "https://token.example.com/?v=1",
    "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "ask",
    "GITHUB_REPOSITORY": "Org/app",
    "CF_ACCESS_CLIENT_ID": "id",
    "CF_ACCESS_CLIENT_SECRET": "secret",
}


def load():
    spec = importlib.util.spec_from_file_location("upload_scans", MODULE_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class UploadScansTest(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = load()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("kics-results/results.json", "a/trivy.sarif", "a/notes.txt", "b/results.json"):
            (self.root / name).parent.mkdir(exist_ok=True)
            (self.root / name).write_text("{}", encoding="utf-8")
        self.requests: list = []
        self.answers: list[int] = []

    def run_curl(self, command, **settings):
        """Stand in for curl. The last argument is the address."""
        url, headers = command[-1], settings["input"]
        self.assertNotIn("secret", " ".join(command))
        if url.startswith("https://token.example.com/"):
            self.assertEqual(headers, "Authorization: Bearer ask\n")
            self.audience = url.split("audience=")[1]
            return mock.Mock(returncode=0, stdout='{"value": "jwt"}\n200')
        self.requests.append((url, headers, command))
        status = self.answers.pop(0) if self.answers else 201
        if not status:
            return mock.Mock(returncode=28, stdout="\n000", stderr="timed out\n")
        return mock.Mock(returncode=0, stdout=f"\n{status}")

    def run_main(self, **settings: str) -> tuple[int, str]:
        self.requests.clear()
        output = io.StringIO()
        with (
            mock.patch.dict(os.environ, {**SETTINGS, **settings}, clear=True),
            mock.patch.object(sys, "argv", ["upload-scans.py", str(self.root)]),
            mock.patch.object(self.mod.subprocess, "run", self.run_curl),
            redirect_stdout(output),
        ):
            return self.mod.main(), output.getvalue()

    def test_each_report_goes_out_with_the_token_of_the_job(self) -> None:
        self.assertEqual(self.run_main()[0], 0)
        self.assertEqual(self.audience, "https%3A%2F%2Fingest.example.com%2Fapi%2Fv2%2Freimport-scan%2F")
        self.assertEqual(len(self.requests), 2)
        url, headers, command = self.requests[1]
        self.assertEqual(url, "https://ingest.example.com/api/v2/reimport-scan/")
        self.assertIn("Authorization: Bearer jwt\n", headers)
        self.assertIn("CF-Access-Client-Secret: secret\n", headers)
        self.assertIn("scan_type=KICS Scan", command)
        self.assertIn("product_name=Org/app", command)
        self.assertIn(f'file=@"{self.root}/kics-results/results.json"', command)

    def test_a_refused_report_fails_and_the_next_one_still_goes_out(self) -> None:
        # A redirect is refused too: Cloudflare sends one to its sign-in page.
        for status in (403, 302):
            self.answers = [status]
            code, output = self.run_main()
            self.assertEqual((code, len(self.requests)), (1, 2))
            self.assertIn(f"::error::trivy.sarif was refused with {status}", output)

    def test_a_server_that_is_off_only_warns(self) -> None:
        for status, reason in ((530, "530"), (0, "timed out")):
            self.answers = [status]
            code, output = self.run_main()
            self.assertEqual((code, len(self.requests)), (0, 1))
            self.assertRegex(output, f"^::warning::.*{reason}")

    def test_wrong_use_and_large_files_fail(self) -> None:
        self.assertEqual(self.run_main(DEFECTDOJO_URL="http://ingest.example.com")[0], 2)
        with mock.patch.object(self.mod, "MAX_BYTES", 1):
            self.assertEqual(self.run_main()[0], 1)
        self.assertEqual(self.requests, [])
        for path in list(self.root.rglob("*")):
            if path.is_file():
                path.unlink()
        self.assertEqual(self.run_main()[0], 1)


if __name__ == "__main__":
    unittest.main()
