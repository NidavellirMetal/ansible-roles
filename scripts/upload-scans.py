#!/usr/bin/env python3
"""Upload the scan reports of a run on main to DefectDojo: upload-scans.py FOLDER

GitHub gives the job a token that lives for minutes, and the ingest checks it. No key of
DefectDojo is stored here. The only secret is the Cloudflare Access service token, which
opens the way to the ingest and nothing behind it.

When the ingest does not answer, the script warns and ends with 0: the server is off at
times, and the server fetches the reports itself at night. A refused report is an error.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path

ENDPOINT = "/api/v2/reimport-scan/"
MAX_BYTES = 20 * 1024 * 1024
KINDS = {
    "grype.json": "Anchore Grype",
    "trivy.sarif": "SARIF",
    "sbom-cdx.json": "CycloneDX Scan",
    "gitleaks.json": "Gitleaks Scan",
    "semgrep.json": "Semgrep JSON Report",
}
SUCCESS = range(200, 300)
# Cloudflare answers with these when the tunnel or the server behind it is down. 0 is no answer.
OFFLINE = {0, 502, 503, 504, 520, 521, 522, 523, 524, 530}


def scan_type(path: Path) -> str:
    """Return the DefectDojo name of a report, or an empty string for another file."""
    name = path.name.lower()
    if name == "results.json" and "kics" in path.parent.name:
        return "KICS Scan"
    return KINDS.get(name, "")


def curl(url: str, headers: dict[str, str], *options: str) -> tuple[int, str]:
    """Send a request with curl, and return the HTTP status (0 without an answer) and the body.

    It speaks only HTTPS and follows no redirect, so no token goes to another host. The
    headers go in through standard input, because every process can read an argument.
    """
    done = subprocess.run(
        ["curl", "--silent", "--show-error", "--proto", "=https", "--max-time", "120"]
        + ["--write-out", "\n%{http_code}", "--header", "@-", *options, url],
        input="".join(f"{name}: {value}\n" for name, value in headers.items()),
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        return 0, done.stderr.strip()
    body, _, status = done.stdout.rpartition("\n")
    return int(status), body


def identity(audience: str) -> str:
    """Ask GitHub for a token of this job, valid only for this address."""
    url = os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=" + urllib.parse.quote(audience, safe="")
    status, body = curl(url, {"Authorization": f"Bearer {os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN']}"})
    if status not in SUCCESS:
        raise SystemExit(f"::error::GitHub gave no token ({status})")
    return str(json.loads(body)["value"])


def upload(base: str, token: str, path: Path) -> tuple[int, str]:
    """Send one report. DefectDojo closes the findings that are no longer in it."""
    fields = {
        "scan_type": scan_type(path),
        "product_name": os.environ["GITHUB_REPOSITORY"],
        "product_type_name": "Research and Development",
        "engagement_name": "ci",
        "test_title": path.name,
        "auto_create_context": "true",
        "close_old_findings": "true",
        "active": "true",
        "verified": "false",
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "CF-Access-Client-Id": os.environ["CF_ACCESS_CLIENT_ID"],
        "CF-Access-Client-Secret": os.environ["CF_ACCESS_CLIENT_SECRET"],
    }
    form = [part for name, value in fields.items() for part in ("--form-string", f"{name}={value}")]
    return curl(base + ENDPOINT, headers, *form, "--form", f'file=@"{path}"')


def main() -> int:
    base = os.environ.get("DEFECTDOJO_URL", "").rstrip("/")
    folder = sys.argv[1] if sys.argv[1:] else ""
    if not base.startswith("https://") or not folder:
        print("::error::usage: DEFECTDOJO_URL=https://... upload-scans.py FOLDER")
        return 2
    reports = sorted(path for path in Path(folder).rglob("*") if path.is_file() and scan_type(path))
    if not reports:
        print("::error::the folder has no report")
        return 1
    token = identity(base + ENDPOINT)
    failed = 0
    for path in reports:
        if path.stat().st_size > MAX_BYTES:
            print(f"::error::{path.name} is larger than the ingest accepts")
            failed = 1
            continue
        status, answer = upload(base, token, path)
        if status in OFFLINE:
            print(f"::warning::the ingest is offline, so no report was uploaded ({status or answer})")
            return failed
        if status in SUCCESS:
            print(f"uploaded {path.name}")
        else:
            print(f"::error::{path.name} was refused with {status}")
            failed = 1
    return failed


if __name__ == "__main__":
    raise SystemExit(main())
