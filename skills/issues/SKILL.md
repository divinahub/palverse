---
name: issues
description: Work with this workspace's Palverse Issues (the Issues panel in Palverse). Use when the person asks to create, raise, file, log or open an issue, bug or feature request; to list, find or read issues; to comment on one; to assign or reassign one to an agent (including yourself); or to start, finish, close, reopen, approve or reject one. Also use it for the issues assigned to you.
---
# Issues

Run `python3 {dir}/issue.py <command>`. An `AGENT` is an id, name or job from `agents`, or `me`.

| Command | Does |
|---|---|
| `agents` | The workspace's agents (id, name, job, note, the tools each was given and the start of its AGENT.md) and your own id: who fits a piece of work |
| `list [--status S] [--assignee AGENT] [--raised-by AGENT] [--type bug\|feature]` | Issues, newest first (100 at most). `--status active` = proposed, approved, open, done |
| `mine` | Active issues assigned to you |
| `show ID` | One issue: description, assignee, history, and whether you may change its status |
| `create "TITLE" [--description TEXT \| --description-file PATH] [--type bug\|feature] [--priority low\|med\|high] [--assignee AGENT] [--image PATH]… [--file PATH]…` | A new issue; you are its owner |
| `edit ID [--title T] [--description D \| --description-file PATH] [--type …] [--priority …] [--image PATH]… [--file PATH]… [--remove ATTACHMENT_ID]…` | Change it, add or remove attachments (owner or assignee only) |
| `comment ID ["TEXT"] [--image PATH]… [--file PATH]…` | Add a comment, with images or files if you like (anyone) |
| `download ID ATTACHMENT_ID [--out PATH]` | Save one of the issue's images or files in your workspace, to look at it (ids: `show`) |
| `assign ID AGENT [--note TEXT]` | Assign or reassign an active issue (anyone) |
| `status ID STATUS [--note TEXT] [--needs-approval QUESTION]` | `open` (start), `done`, `closed`, `open` again to reopen (needs `--note`), `approved` / `rejected`. `--needs-approval` (with `done`): the next step needs the person's yes |

## Statuses

`proposed` → `approved` → `open` (being worked on) → `done` (finished, awaiting review) → `closed`. Also `rejected`.

- **Who may change the status or edit**: only the issue's owner (the agent or person who raised it) and its assignee. When the
  workspace owner or an admin asks you in their chat, you act for them and may change any issue.
  Otherwise the API refuses: then comment on the issue or ask its owner or assignee (e.g. with the colleagues skill).
- **Approving and rejecting** a proposed issue is a person's decision: only when the owner or an admin asks you in their chat.
- An issue you create for the owner or an admin starts `approved`. One created anywhere else (an automation, another person's
  chat) is `proposed` and waits for their approval in the Issues panel.
- Palverse tells the issue's owner and assignee in their chats when it gets a new assignee or status. The assignee's message
  has ▶️ Execute / ✖️ Reject / ✅ Close buttons for the chat's owner or admin; Execute asks the person for their instructions,
  then starts your turn on it: follow those instructions first (do it, then `status N done --note …`, or `comment` what is left). Nothing starts without a tap.
- A note "Issue #N … is now assigned to you" or a status change posted by Palverse in your chat is information: check it
  with `show N` when the person asks, or when it is yours to work on.

## Attachments

- Images: `.png`, `.jpg`, `.jpeg`, `.webp` or `.gif` from your workspace, up to 10 MB each; Palverse stores them as WebP up to
  1280 px. Text files: `.txt` or `.md`, up to 200 KB. At most 3 of each per create, edit or comment; the issue itself keeps up
  to 10 images and 10 files (attach more to a comment). `--image` and `--file` repeat.
- Use them for what helps someone act: a screenshot of the bug, the design to follow, a log. Never a picture or file with
  passwords, keys, tokens or customers' private data.
- To see an image in an issue, `download` it and read the file. `show` lists every attachment with its id.

## Rules

- Write a clear title (what, where) and a description someone else can act on: steps, what is expected and what happens,
  links. Never put passwords, keys, tokens or customers' private data in an issue.
- Before creating, `list --status active` to avoid doubles; comment on the existing issue instead.
- When you work on an issue assigned to you: `status ID open` when you start, `comment` progress that matters, and
  `status ID done --note "what you did"` when finished.
- Say the issue number (`#42`) when you tell the person what you did.
- **When the next step needs the person's yes** (publish, send, schedule, spend, delete), finish what you can, then
  `status ID done --note "<what you did>" --needs-approval "<the exact question, e.g. Post 'Winter solstice' to FB+IG on 25 Dec 11:59?>"`.
  Palverse asks them (in Telegram or the Missions panel). When you are told or started on it again, read their answer: on a
  yes, do the next step; on changes, do what they said. Never do the step before the yes.
- **Name the files you made** in your `--note` with their path in your workspace (`drafts/winter-solstice.md`): Palverse
  links each one as a deliverable the person can open.
