# Security Policy

Security is a day-one requirement for jt-ipam: every module and every pull request
is reviewed against the **OWASP Top 10:2025** checklist, and every release must pass
an OWASP ZAP baseline scan with zero new findings before it is published.

繁體中文: [SECURITY_zh-TW.md](SECURITY_zh-TW.md) · 日本語: [SECURITY_ja.md](SECURITY_ja.md)

## Supported versions

Only the latest release receives security fixes; please upgrade before reporting.
Releases are frequent and a fix is delivered as a new release, not as a backport onto an
older one. Releases are tagged (`vX.Y.Z`) from `v0.6.8` onwards.

## Reporting a vulnerability

**Please do not open a public issue.**

- GitHub: use **Report a vulnerability** on the [Security tab](https://github.com/jasoncheng7115/jt-ipam/security)
  (private vulnerability reporting)
- Email: service@jason.tools

Include the affected version, reproduction steps and impact. We aim to acknowledge within
3 business days, and for confirmed issues to release a fix and publish a GitHub Security
Advisory within 7 days.

## Security advisories

Published advisories: https://github.com/jasoncheng7115/jt-ipam/security/advisories

An advisory is published for every exploitable issue fixed in a release, after the fixed
release is out. Pure hardening and dependency upgrades that do not affect jt-ipam are listed
in the release notes only.

## Scope highlights

- TLS is mandatory (nginx reverse proxy or uvicorn self-signed).
- Secrets (DNS credentials, SNMP, API tokens) are encrypted at the application
 layer, each bound to its purpose with AES-GCM associated data; passwords use
 argon2id.
- Two-factor authentication (TOTP) can be required for administrators or for
 everyone, with one-time recovery codes; a TOTP code cannot be replayed.
- Server-side sessions: the refresh token lives only in an HttpOnly, SameSite=Strict
 cookie and is rotated with reuse detection; sign-out, deactivation and admin
 revocation take effect immediately, and open consoles are closed within 30 seconds.
- Outbound connections are checked at connect time for HTTP and before connecting
 for every other protocol (cloud metadata, link-local and reserved addresses are
 blocked; consoles also refuse loopback).
- Audit events are chained with SHA-256, append-only in the database, anchored
 externally, and include exports and secret reveals.
- Daily backups can be encrypted with a passphrase.
- What maps to ISO/IEC 27001:2022 and ISO/IEC 42001:2023 controls, and how to verify each item,
 is in [docs/COMPLIANCE.md](docs/COMPLIANCE.md).

## Accepted risks (documented, with compensating controls)

These are known scanner findings that cannot be removed without disproportionate
cost (e.g. replacing the UI framework), kept here for audit transparency. Each is
neutralised in practice by the surrounding controls.

### CSP `style-src 'unsafe-inline'` (rated *Medium* by ZAP rule 10055)

- **Why it cannot be removed:** the frontend is Vue 3 + Naive UI. Vue's `v-show`,
  dynamic `:style` bindings and Naive UI's floating-element positioning all emit
  inline `style="…"` **attributes**. CSP has no way to allow inline style
  *attributes* with a nonce or hash (nonces/hashes apply only to `<style>`
  blocks), and adding a nonce makes browsers *ignore* `'unsafe-inline'`, which
  would break every `v-show`/`:style` in the app. This is a CSP-level limitation
  shared by all major Vue/React component libraries (MUI, Angular Material, …).
- **Why the real risk is low (compensating controls):**
  - `script-src 'self'` (no `unsafe-inline` for scripts) → injected CSS cannot
    execute JavaScript.
  - `img-src 'self' data: blob:` and `connect-src 'self'` → injected CSS cannot
    exfiltrate data (the classic attribute-selector + external-image trick is
    blocked; no external origins are reachable).
  - Output is auto-escaped by Vue, so there is no injection point to begin with.
  - `inline-theme-disabled` is enabled on Naive UI's config provider, moving
    theme styling out of inline attributes into `<style>` blocks to minimise the
    inline surface.
- **Net effect:** at most cosmetic CSS tampering, never code execution or data
  theft. Tracked in `deploy/zap-baseline.conf`.

### Other choices a source code review points out

- **A device's own attributes**: an account that may read a device also sees its primary IP, MAC addresses, rack and
  location names, even without a grant for that subnet, rack or location. They are what the device page is about. The
  subnet, rack or location itself stays closed. In the same way a list names the unit and the place that an object
  belongs to, without opening them.
- **OIDC**: when the ID token cannot be validated, the identity is read from the provider's UserInfo endpoint with the
  access token just received over TLS. Some providers sign in ways that cannot be checked locally.
- **Host names in non-HTTP protocols** (LDAP, SMTP, SSH and similar) are resolved and checked before the connection, and
  the protocol library resolves them again. Such addresses are entered by administrators; TLS and host keys identify the
  server. HTTP connects to the address that was checked.
- **Packages from PyPI and npm** are downloaded and built by an account of its own (`jtipam-build`), never by root and
  never by the service account. Their code still becomes part of the backend and of the web UI, as in any software that
  uses packages. The program directory belongs to root and the service account can only read it; `doctor` checks this.
  The first upgrade to 1.0.47 still starts from a directory that belongs to the service account and converts it.

## Release gate

Before every release we run a ZAP scan (HTTP + behind the public reverse proxy)
and require **no findings beyond the documented baseline** above
(`deploy/zap-baseline.conf`), i.e. zero new High/Medium/Low.

CI also runs a ZAP baseline scan on every push, against the real nginx configuration
and a production build of the frontend; any alert outside the baseline fails the build.

When in doubt about whether something is a security issue, report it privately
and we will triage.

## Software bill of materials (SBOM)

Every site can download a CycloneDX 1.5 SBOM of what it actually runs: Admin > Version Info >
Download SBOM, or `sudo /opt/jt-ipam/scripts/jt-ipam.sh sbom`. It lists the Python packages installed
on that host (backend dependencies are minimum versions, so what pip installed can be newer than at
release time) and the npm packages bundled into the web UI. For every version tag, CI attaches an SBOM
of the release build to the GitHub Release, validated against the CycloneDX 1.5 schema.

## Security report of each release

From 1.0.44 on, every GitHub Release carries `jt-ipam-security-<version>.md` (and `_zh-TW.md`): results of the automated checks
and tests, accepted dependency findings with their end dates, ZAP and CodeQL results, the AI source code review by OpenAI Codex,
the regression tests of every published advisory, and what was not checked. It is written by `security/report.py` from the CI run
of the released commit. These are the project's own checks, not a certification.

<a id="scan-scope"></a>
## Source code scanning scope

For third-party source code analysis (SAST). These paths are not product code; scanning them only adds false positives:

- **Test code**: fake credentials, tokens and attack strings on purpose: `backend/tests/`, `frontend/e2e/`, `frontend/src/**/__tests__/`, `scripts/tests/`
- **Test targets and install gates**: simulated devices and fresh-install / upgrade checks, run on the development host only: `scripts/*-test-target/`, `scripts/router-test-targets/`, `scripts/kerberos-test-kdc/`, `scripts/test-fresh-install.sh`, `scripts/test-upgrade.sh`, `scripts/test-install-scenarios.sh`, `scripts/smoke-test.sh`, `scripts/upgrade-fixture.sql`
- **Third-party code** (guacamole-common-js): component vulnerabilities are covered by the SBOM and Dependabot: `frontend/src/vendor/`
- **Documentation site** (GitHub Pages) and screenshots: `docs/`
- **Development and release tools**: neither the service nor the install scripts run them: `scripts/publish/`, `frontend/scripts/`, `scripts/ci.sh`, `scripts/dev.sh`, `scripts/docs-shots.mjs`, `scripts/gen-compliance-docs.py`, `scripts/check-md-bold.py`, `scripts/demo_dataset.py`, `scripts/gen_floorplan.py`
- **Dependency lock file**: `frontend/pnpm-lock.yaml`

**Always in scope**: `backend/app/`, `backend/alembic/` (migrations run on the customer's database), `frontend/src/` (except the paths above), `agent/`, `deploy/` (including the Dockerfile), the install / upgrade / backup / sync scripts under `scripts/` (`jt-ipam.sh`, `bootstrap.sh`, `jt-ipam-upgrade.sh`, `jt-ipam-sync.py`, `jt-ipam-backup.sh`, `run-backend.sh`, `sql/`, `guacd/` and the rest), and `.github/workflows/`.

The same list is in `sonar-project.properties` (SonarQube; test code is marked as tests), `.semgrepignore` (Semgrep), `.snyk` (Snyk Code), `[tool.bandit]` in `backend/pyproject.toml` (Bandit, run with `-c pyproject.toml`; it covers `backend/` and so excludes only its tests) and `.gitattributes` (GitHub linguist). Tools configured on their own server, such as Checkmarx, have no repository file: set these paths there. GitHub CodeQL here scans everything, test code included. `backend/tests/test_scan_exclusions.py` fails when the files disagree, when an excluded path no longer exists, or when product code is excluded.
