# Contributing to Palverse

Thanks for helping. Bug reports, fixes, docs, translations, new skills and ideas are all welcome.

## Before you start
- **Bugs and ideas:** open an issue (use the templates). For a larger change, open an issue first so we can agree on the approach
  before you spend time on it.
- **Security problems:** never in a public issue. Email security@palverse.io (see [SECURITY.md](SECURITY.md)).
- **Questions:** GitHub Discussions.
- Everyone follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Set up
```bash
docker compose up        # MongoDB, the API (reloads on save), the frontend build (rebuilds on save), demo data
```
Open http://localhost:8080 → **Dev sign-in** → `owner@example.com`. Details in the README ("Run locally").
How the code fits together: [docs/architecture.md](docs/architecture.md).

## Run the tests
```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r api-py/requirements.txt -r api-py/requirements-dev.txt
pytest api-py/tests                                   # the API (each *_test.py script, in-memory Mongo, no network)
pip install -r sitebuilder/service/requirements.txt -r sitebuilder/gateway/requirements.txt
pytest sitebuilder/service/tests sitebuilder/gateway/tests
cd frontend && npm ci && npm test
```
CI runs all of these on every pull request, plus a secret scan and the `docker compose` stack. A pull request is merged only
when they pass.

## Making a change
1. Fork, then branch from `main` (`fix/…`, `feat/…`, `docs/…`).
2. Keep a pull request to one change. Add or update a test for any behaviour you change: API tests are plain scripts in
   `api-py/tests/<area>_test.py` (fakes for Telegram, the agent host and Mongo are already there to copy from).
3. Follow the style of the file you are in. Python: standard library first, short functions, docstrings that say *why*.
   Frontend: plain ES modules, no framework; escape everything you put into HTML (`esc()`).
4. User-facing text: short, plain sentences that say what happened and what to do next.
5. Never commit secrets, real emails or customer data. Use `example.com` / `acme` style names in tests and docs.
   The pre-commit hook checks for secrets: `pip install pre-commit && pre-commit install`.
6. Update the docs (`docs/`, `.env.example`) when you add a setting or change behaviour.

## Sign your commits (DCO)
By contributing you certify the [Developer Certificate of Origin](https://developercertificate.org/): you wrote the change or
have the right to submit it under this project's licence. Add a sign-off line to every commit with `git commit -s`:
```
Signed-off-by: Your Name <you@example.com>
```

## Licence
Palverse is licensed under the [GNU AGPL-3.0](LICENSE). Your contributions are licensed under the same terms.

## Good places to start
- Issues labelled **good first issue** or **help wanted**.
- A new skill for agents: see [docs/writing-skills.md](docs/writing-skills.md).
- Docs: anything that confused you while setting up is worth a fix.
