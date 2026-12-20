# Airtable and Supabase for agents

One account of each per workspace, connected by an owner or admin in the ☰ menu → Connectors. Palverse keeps the key
(encrypted, `tool_accounts`) and calls the service for the agent; the agent's skill reaches `/api/airtable` or `/api/supabase`
only with a per-turn token (scopes `airtable` / `supabase`, listed in `GRANTS` in `sitebuilder/service/skills.py`).
Code: `api-py/data_tools.py`, skills `skills/airtable`, `skills/supabase`. Nothing here costs Palverse anything: the calls run
on the workspace's own Airtable / Supabase plan.

## Airtable

- Connect with a **personal access token** (`pat…`) from <https://airtable.com/create/tokens>, scopes `data.records:read`,
  `data.records:write`, `schema.bases:read`, `schema.bases:write`, limited to the bases the agents should use. Checked
  with `GET /v0/meta/whoami`.
- Agent: list bases, tables with fields and views, list records (formula filter, view, fields, sort, paging), create and
  update records (sent 10 per request, `typecast` on, up to 100 per call), delete records (up to 50).
- Schema (needs `schema.bases:write`): create a table, add fields (one Airtable request each; existing names are skipped;
  number/currency/date/checkbox/rating/select fields get default options), rename a field or change its description.
  Airtable's API cannot change a field's type or delete fields or tables.
- Airtable allows 5 requests a second per base; a 429 comes back to the agent as an error to retry.

## Supabase

- Connect with the **project URL** and an **API key**. Checked by reading the REST root (`/rest/v1/`, the OpenAPI list of
  exposed tables).
  - *Publishable* (`sb_publishable_…`) or legacy *anon* key: Row Level Security policies apply.
  - *Secret* (`sb_secret_…`) or legacy *service_role* key: bypasses RLS; the agents can change any table the API exposes.
    The Connections row says which kind is saved.
- Agent (PostgREST): list tables and columns, select (filters, order, select; at most 1000 rows), insert (up to 1000 rows),
  update and delete (**a filter is required**: never the whole table), call database functions (`/rpc/<name>`).
- Only the `public` schema (whatever the project exposes to its API); no SQL, no storage, no auth admin.
