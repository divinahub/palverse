# API for mobile apps

The endpoints a phone app needs to work with a Palverse server: sign in, follow the office live, chat with agents, and manage
missions, brains, tools, automations and files. The web app uses the same API. All of it works on a self-hosted install.

Code: `api-py/app.py` (router, missions, live updates), `accounts.py` (sign-in), `app_chat.py` (chat), `staff_wiring.py` (agent
settings), `tool_accounts.py` (connections), `automations.py`, `workspace_files.py`.

## Basics

- **Address**: your server, e.g. `https://ai.example.com`. Use https for anything beyond your own network.
- **Bodies and answers** are JSON (`Content-Type: application/json`), except files and the live stream. Times are epoch milliseconds.
- **Errors** have a 4xx or 5xx status and `{"error": "…"}`, a sentence you can show. `401`: sign in again. `403`: this person may
  not do it. `409`: not possible in the current state. `429`: too many tries, or a limit is reached.
- **Session**: signing in sets the `pv_s` cookie, and choosing a workspace sets `pv_t`. Keep both in the app's cookie store and send
  them with every request, including images and files. There are no API keys for people.
- **`Origin`**: a write with an `Origin` header the server does not know is refused (403). Native apps normally send none.
- **Roles**: `owner`, `admin` and `member`. Members can follow the office and work with missions. Chat, agents, brains, tools,
  automations and files are for owners and admins.
- Put ids in a path URL-encoded.

## Sign in

| Request | Does |
|---|---|
| `GET /api/auth/config` | What this server offers. `password`: email and password sign-in. `setup`: not set up yet, so open `/setup` in a browser first. `devLogin`: local development sign-in |
| `POST /api/auth/password` `{email, password}` | Signs in and sets the session cookie. `401` when they do not match, `429` after too many tries |
| `POST /api/auth/dev` `{email}` | Local development only (`devLogin`) |
| `GET /api/logout` | Ends the session on this device. Answers with a redirect to the sign-in page |
| `GET /api/me` | `email`, `name`, `tenant` (the current workspace, with your `role`), `tenants` (all of yours), `edition` |
| `PUT /api/me/profile` `{name}` | Your name in this workspace, 1 to 40 characters |
| `POST /api/tenant` `{tenant}` | Switches to another of your workspaces |

```sh
curl -c jar -H 'Content-Type: application/json' -d '{"email":"ada@example.com","password":"…"}' https://ai.example.com/api/auth/password
curl -b jar https://ai.example.com/api/me
```

## The office, live

| Request | Does |
|---|---|
| `GET /api/activity` | The office now: `bots` (agents with `work.state`, the current task and the last message), `feed` (latest events) and today's `totals` |
| `GET /api/stream` | The same as Server-Sent Events, for as long as the app is open |

Events to handle on the stream:

- `activity`: the whole answer of `GET /api/activity`. It is also the first event, so replace what you have.
- `issues`: a mission changed. Read the list again.

Ignore events you do not know. Reconnect after about 5 seconds when the connection drops. Quiet periods are normal: the server does
not send keep-alives.

## Agents

| Request | Does |
|---|---|
| `POST /api/staff` `{name}` | A new agent. `bot.id` in the answer is its id, used as `{agent}` below |
| `PATCH /api/staff/{agent}` `{staff}` | Renames it |
| `GET /api/wiring` | All agents with their settings, the workspace's brains (`pool`), the kinds of brain it may add (`brains`) and the tools |
| `GET /api/wiring/{agent}` | One agent's settings |
| `PUT /api/wiring/{agent}` `{enabled}` | Pauses (`false`) or resumes (`true`) it |

## Chat

Your own conversation with one agent.

| Request | Does |
|---|---|
| `GET /api/agentchat/{agent}` | `log` and `busy`. A line has `r` (`user`, `out`, `error` or `file`), `t` (text), `ts`, and for a file `name` and `fid` |
| `POST /api/agentchat/{agent}` `{text}` | Sends a message, up to 8,000 characters. Answers `202` at once: the reply appears in `log`, so read the chat again while `busy` |
| `POST /api/agentchat/{agent}/stop` | Stops the current reply |
| `DELETE /api/agentchat/{agent}` | A new, empty conversation. `409` while a reply is running |
| `GET /api/agentchat/{agent}/file/{fid}` | A file the agent sent, as a download. `?inline=1` shows an image in place |

## Missions

The web app calls them missions; the API calls them issues. Statuses: `proposed` → `approved` → `open` (being worked on) → `done`
(waiting for review) → `closed`, or `rejected`.

| Request | Does |
|---|---|
| `GET /api/issues` | `{issues: […]}`, newest first, at most 500. Filters take one or more values with commas: `status`, `assignee`, `type`. Older ones: `before={id}` |
| `GET /api/issues/{id}` | One, with its `history`, `images` and `files` |
| `POST /api/issues` `{type, title, description, priority}` | A new one. `type` is `feature` or `bug`, `priority` is `low`, `med` or `high` |
| `PATCH /api/issues/{id}` | Changes `title`, `description`, `type`, `priority` or `assignee` |
| `POST /api/issues/{id}/approve` `{assignee, note}` | Approves it and gives it to an agent |
| `POST /api/issues/{id}/reject` `{note}` | Rejects it |
| `POST /api/issues/{id}/proceed` `{note}` | Says yes to finished work that waits for one (below) |
| `POST /api/issues/{id}/reopen` `{note}` | Sends finished work back. The note is required |
| `POST /api/issues/{id}/close` `{note}` | Closes finished work. Owners and admins can also close others with `{"force": true}` |
| `POST /api/issues/{id}/comment` `{comment}` | Adds a comment |
| `GET /api/issues/{id}/images/{image}`, `GET /api/issues/{id}/files/{file}` | An attachment: a WebP image or a text file |

Except for lists, each answer is the mission as it is now.

**When an agent asks for a yes.** An agent can finish part of the work and ask before the next step, such as publishing. The mission
is then `done` and has `approval: {ask, by, ts}`. Show the question with three choices: `proceed` (yes), `reopen` with what to
change, or `close`. `proceed` sets the mission back to `open`, removes `approval`, and tells the agent. `409` means it is no longer
`done`.

## Brains

| Request | Does |
|---|---|
| `PUT /api/wiring/{agent}/brain` `{id}` | Gives the agent a brain from the workspace's pool |
| `POST /api/wiring/_/brain-pool` `{name, type, provider, model, auth: "token", token}` | Adds a brain that uses an API key. `type`, `provider` and `model` come from `brains` in `GET /api/wiring` |
| `POST /api/wiring/_/brain-pool/{brain}/verify` | Checks that it works. This waits for the AI service: allow 75 seconds |
| `DELETE /api/wiring/_/brain-pool/{brain}` | Removes it. `409` while an agent uses it |
| `POST /api/wiring/_/llm` `{provider, name, key}` | Saves an AI key that tools can use |

Keys are stored encrypted and never sent back. Do not keep them in the app.

## Tools and connections

| Request | Does |
|---|---|
| `PUT /api/wiring/{agent}/tools` `{tools, apps}` | The tools this agent may use, as the complete list |
| `PUT /api/wiring/{agent}/mcp` `{ids}` | The workspace's MCP servers it may use |
| `GET /api/wiring/{agent}/connections` | Which accounts its tools work through, and the mail providers |
| `PUT /api/wiring/{agent}/connections/{tool}` | Connects a tool with a key or password. The fields depend on the tool |
| `GET /api/wiring/{agent}/connections/composio/catalog` | The apps Composio can connect, by group, with their state |
| `POST /api/wiring/{agent}/connections/composio/signin` | `{url}`: the page to sign in to Composio |
| `POST /api/wiring/{agent}/connections/composio/link` `{toolkit}` | `{url}`: the page to connect one app |

Open these pages in the browser, not in a web view, and read the connections again when the app comes back.
`POST …/connections/email/oauth` is not available on a self-hosted install: connect Gmail and Outlook through Composio.

## Automations and calendar

| Request | Does |
|---|---|
| `GET /api/wiring/{agent}/automations` | Its automations, each with its schedule, next run and recent runs (`history`) |
| `PUT /api/wiring/{agent}/automations/{id}` `{enabled}` | Turns one on or off |
| `POST /api/wiring/{agent}/automations/{id}/run` | Runs it now |
| `DELETE /api/wiring/{agent}/automations/{id}` | Deletes it |
| `GET /api/wiring/_/calendar?from=&to=` | Every agent's automations between two times |

## Files

One agent's files are under `/api/wiring/{agent}/workspace`. The notes all agents share (the company brain,
[agent-brain.md](agent-brain.md)) are under `/api/wiring/_/company-brain`. Both work the same way:

| Request | Does |
|---|---|
| `GET {base}?path={folder}` | A folder: `entries` with `name`, `dir`, `mtime` and `size`. Leave `path` empty for the top |
| `GET {base}/text?path={file}` | A text file to show or edit |
| `PUT {base}/text` `{path, text, mtime}` | Saves it. Send the `mtime` it had when you opened it: if an agent changed it since, the answer is `409` and nothing is overwritten |
| `GET {base}/file?path={file}` | Any file, as a download |

These need the agent host: `503` means it is not set up.
