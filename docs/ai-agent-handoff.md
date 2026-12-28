# AI agent handoff — ansible-roles

*Last updated: 2026-12-28 — 3.0.0: proprietary license, stricter role input, and gates that fail when they check nothing.*

## Identity

| Field | Value |
|-------|-------|
| Remote | <https://github.com/NidavellirMetal/ansible-roles> (public) |
| Guardrails | submodule `docs/guardrails` tag **1.23.0** → `dbf920f7bdf22f763221895a05be995aa1bb6bc5` |
| Scaffold | submodule `.github/scaffold` tag **1.23.0** → `6147210a9d803e4d94833f325843cd50dc27fa9b` |
| commondevops pin | tag **v6.33.0** → `f7932e71ccde0323e83423dc58a2633d8d1a6341` |
| containerdevops pin | tag **6.27.0** → `ddad4e921bbc52089d9b18ca6f1886cf6a3065ef` |

## Delivery status

| Epic | Status |
|------|--------|
| AR-ROLE-001 | Done |
| AR-PIN-001 | Done. Synced |
| AR-ROLE-002 | Done. Synced |
| AR-ROLE-004 | Done in 2.1.0. Fail-closed input and pinned keys |
| AR-ROLE-005 | Done in 3.0.0. Input that opens the host, and gates that checked nothing |
| AR-REPORTACT-001 | Done in 3.0.0. Report action of NjordLabs |
| AR-CI-001 | Done. Synced |
| AR-ROLE-003 | Done. Role `git_core` |
| AR-CI-002 | Done. Public `workflow_call` plus a token-free Ansible job |

`docs/guardrail-deviations.yml` is empty.

## Commands

```sh
git submodule update --init --recursive
bash scripts/check-ci-local.sh                  # lint and the CI jobs that can run here
RUN_MOLECULE=1 bash scripts/check-ci-local.sh   # also the six scenarios, three at a time
```

`scripts/run-ops-local.sh` runs the commondevops jobs of `ci.yml` from the commit that
`ci.yml` pins. It reads HEAD, so commit first. It prints the jobs that only CI can run.

`scripts/lint-doc-links.py` is vendored from methodologies **1.19.0**
`common/scripts/lint-doc-links.py`. Issue sync validate (no writes):

```sh
python3 .github/scaffold/scripts/issues-sync.py --yaml docs/issues.yml --validate-only
```

## Known pitfalls

- **Private submodules.** `GITHUB_TOKEN` cannot clone `docs/guardrails`. The
  thresholds job needs Actions secret `GUARDRAILS_READ_TOKEN` (contents read on
  `pirlruc/guardrails`). Dependabot skips that job (CI-024).
  `common-ansible-verify` passes an empty `check_script` so it does not run
  the reader that needs the submodule.
- **Private CI images.** This repo has no `GHCR_READ_TOKEN`. infra-lint,
  secrets-sast, and supply-chain pass public
  `ghcr.io/catthehacker/ubuntu:act-24.04` with `mount_runner_git: false`.
  The called workflow still logs in with `github.token`, which can pull that
  public image. Do not switch those jobs to `ghcr.io/pirlruc/ci-lint` without
  a packages read token. Fold the digest onto the next line. Yamllint's
  120-character limit rejects it on one line.
- **Galaxy outage.** `requirements-git.yml` installs the same collection versions from GitHub. CI, the devcontainer, and `check-ci-local.sh` use it only while Galaxy does not answer. A version changes in both files; `tests/test_requirements.py` compares them.
- **Hashed requirements.** `requirements.txt` already has `--hash` lines.
  `common-ansible-verify` and `scripts/check-ci-local.sh` both pass
  `--require-hashes` (CI-039). Direct pins live in `requirements.in`.
  Recompile with
  `uv pip compile requirements.in --python 3.13 --generate-hashes --universal -o requirements.txt`.
- **License.** Proprietary since 3.0.0, with the wording of the other Nidavellir Metal
  repositories. Releases up to 2.1.0 stay MIT. Private vulnerability reporting is
  enabled (SC-POL-001).
- **Dependabot docker.** Its proxy blocks every host that is neither on its default list
  nor a declared registry ("egress not allowlisted"). `registry.suse.com` and its token
  host `scc.suse.com` need no login, so an organization owner must add both as anonymous
  registries. `dependabot.yml` accepts a `docker-registry` only with a user name.
- **Pins.** `scripts/check-all-pins.sh` is the pin gate. It calls
  `check-submodule-pins.sh`, which every scaffold sync overwrites, and then checks
  the scaffold submodule. Update both files with a pin bump.
- **Report workflow.** `guardrails-report.yml` names the NjordLabs action before the
  scaffold template does. Keep that when a sync offers the old owner.
- **SLES hadolint.** Molecule Dockerfiles pin `python3`, `shadow`, and `sudo`
  to the SLE-BCI 16.0 x86_64 product repo versions for base digest
  `sha256:60c29bd0b778`. Refresh those pins when the base digest changes.
- **`uses:` on one line.** `run-ops-local.sh` finds the pin with `sed`, so a folded
  `uses: >-` hides it.
- **Names with `key` and a hex value.** gitleaks reads them as a secret, also in branch
  history. The SLES key fingerprint is `docker_suse_repo_fingerprint` for that reason.
- **Transactional SLES.** `sles-docker` covers the calls with a stand-in in `prepare.yml`.
  A real snapshot and its reboot are not tested.
- **Molecule.** Needs a Docker daemon. `.cursor/install.sh` does not install one.
  Cloud Agents run the lint gates, not Molecule.
- **Global git insteadOf.** This environment rewrites `https://github.com/` to
  the app token, which cannot read the private submodules. `ci-init-guardrails.sh`
  sets a longer `insteadOf` for the guardrails URL only.

## Suggested next work

1. Read the first monthly Dependabot run after 3.0.0. The docker job should read
   `registry.suse.com`.
2. CI images: three jobs install packages at run time on a public image, because this
   repository was public without a package token. `GHCR_READ_TOKEN` exists now.

## Recent history

- 2026-12-28: 3.0.0. Every finding of the external review was tested first. See the changelog.
- 2026-12-24: 2.1.0. See the changelog. #59 was superseded: its lock dropped the
  platform markers, because Dependabot does not compile with `--universal`.
- 2026-11-25: Annotated tag `1.1.1` is on `f5b8994` and the GitHub
  Release is published. It covers the license, hashed pip install, and
  the actions CodeQL workflow.
- 2026-11-24: Root MIT `LICENSE` and `SECURITY.md`. Local pip install passes
  `--require-hashes` against the existing hashed `requirements.txt`. Pins
  are guardrails 1.17.1 and github-scaffold 1.14.3. `codeql.yml` calls
  `common-codeql` at commondevops v6.12.0 for the actions language.
- 2026-11-15: Fold the public CI image digest so yamllint's 120-character
  limit passes. Call commondevops and containerdevops 6.5.0. Molecule, yamllint,
  and ansible-lint go through `common-ansible-verify`. `token-probe.yml` is
  replaced by `common-token-audit`. Requirements are hash-locked.
- 2026-09-29: Call public commondevops 5.1.2 and containerdevops 5.0.4
  workflows with the read tokens. Pin SLES zypper package versions. Add
  role `git_core`.
- 2026-09-29: Pin guardrails 1.8.0 and github-scaffold 1.7.0 as submodules.
  Ansible floor 2.20. Molecule playbooks are in the ansible-lint scope.
  Companion issues: commondevops#157, commondevops#158, containerdevops#122,
  containerdevops#123, github-scaffold#146, guardrails#181.
