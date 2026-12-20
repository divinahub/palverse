# Security policy

**Please do not report security problems in public issues, discussions or pull requests.**

Email **security@palverse.io** with:
- what is affected (component, file or URL) and the version or commit,
- how to reproduce it, and what an attacker could do with it,
- any logs, requests or proof-of-concept code (redact real data and credentials).

We reply within 3 working days, keep you updated while we fix it, and credit you in the release notes unless you prefer otherwise.
Please give us a reasonable time to release a fix before you publish anything.

## In scope
The code in this repository: the API (`api-py/`), the frontend (`frontend/`, `site/`), the website host and agent host
(`sitebuilder/`), the channel and insights services, the desktop agent and the skills.

Of particular interest: authentication and sessions, workspace isolation (one workspace reading or changing another's data),
the agent sandbox, skills that run on the agent host, webhooks, file uploads, and anything that exposes stored credentials.

## Out of scope
Findings that need a compromised server or account, rate limits on non-sensitive endpoints, missing security headers without
a concrete attack, and reports from automated scanners without a working proof.

## For people running Palverse
Keep secrets in the secrets folder (`PV_SECRETS`), never in git or environment files that are committed. `PV_DEV_LOGIN` is for
localhost only. Run customer workspaces in the agent sandbox. See docs/self-hosting.md.
