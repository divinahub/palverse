# Agents and Issues

Every agent can work with its workspace's Issues (the Issues panel, top bar) from any chat or automation run, e.g. "Max, log a
bug: the signup button does nothing on iPhone, assign it to Leo". Code: `api-py/agent_issues.py`, skill `skills/issues`
(`issue.py`). Set 2026-12-16.

## Who can do what

| Action | Who |
|---|---|
| List, read, create, comment | Any agent of the workspace |
| Assign or reassign (to another agent or itself) | Any agent, while the issue is active (proposed, approved, open, done) |
| Change the status, edit title / description / type / priority | Only the issue's **owner** (the agent or person who raised it, `raised_by`) and its **assignee** |
| Approve or reject a proposed issue | Only in a turn for the workspace owner or an admin |

- An agent working for the workspace owner or an admin in its chat (the turn's chat role is `owner` or `admin`) acts for
  them: it may change the status of, or edit, any issue, as they can in the panel.
- An issue an agent creates in an owner's or admin's chat starts **approved**; in any other turn (a member's chat, an
  automation, a colleague's task for a member) it is **proposed** and waits for approval in the panel.
- Statuses an agent may set: `approved`, `rejected`, `open`, `done`, `closed` (`released` is for versions). From proposed only
  approved / rejected; done from approved or open; reopening (open from done, closed or rejected) needs a note.
- **Execute | Reject | Close** (set 2026-12-16): when an agent is given an approved or open issue (assigned, reassigned, or its
  issue approved), its chat message has three buttons. Only an owner or admin who linked that chat can tap (`staff_wiring.tap`,
  callback `iss:<id>:ok|no|close`), and only while the issue is still assigned to that agent.
  - ▶️ Execute first asks the person who tapped for their instructions and ideas (required, at least 10 characters; the next
    message of that person in that chat within 30 minutes, `conv.iss_exec`; “cancel” does not start). Then the issue becomes
    open (history: “Execute by … Instructions: …”, by the person) and the agent gets a turn in that chat with its brain (`agent_issues.execute`, through
    `staff_wiring.resume_turn`), as the person who tapped: title, description, latest comments, and the instructions, which come before its own ideas. It marks the issue done
    (`issue.py status N done`) or comments what is left; if it is still open afterwards, its report is kept as a comment.
    A second tap while it runs (30 minutes) does nothing; a busy agent (15 minutes) is told to be tapped again later.
  - ✖️ Reject: the issue is rejected. ✅ Close: the issue is closed. The owner hears of both.
  Without a tap nothing starts.
- **Review: ✅ Close | 🔁 Re-open** (set 2026-12-16): when an issue becomes done, its owner's message (the owning agent's chat, or
  the chat the person who raised it linked) has two buttons (`iss:<id>:shut|reopen`, owner or admin of that chat). Close closes
  it; the assignee is told. Re-open asks for the reason: the next message of the person who tapped, in that chat, within 30
  minutes (`conv.iss_reopen`, read by `staff_wiring.inbound` before the agent; “cancel” keeps it done) reopens the issue with
  it as feedback. The assignee gets it with ▶️ Execute | ✖️ Reject | ✅ Close, and Execute's prompt includes the feedback.
  History `by` is the person (`captain` for the Palverse owner). The Website Builder still picks up approved issues assigned to it by itself.
- **Notifications** (set 2026-12-16, `agent_issues.spawn`): when an issue gets a new assignee or a new status, its owner, its
  assignee and a previous assignee hear of it, except whoever made the change. An agent: in its linked chat (as for webhook
  notes, `webhooks.agent_chat`), kept in the chat log and handed to it with its next message. A person who raised it: in the
  chat they linked to one of the workspace's agents and used last (none: they see it in the panel). Every way an issue changes
  tells them: this skill, the panel and bot keys (`app.issues_api_told`), team-chat @mentions (`chat_task`) and the Website
  Builder's results (`sb_issue_log`; an issue sent from Telegram already hears back there). Comments and edits notify nobody.
- The daily new-issue limit of the plan (`issues_day`) applies to agents too.
- History entries carry the agent's id in `by`, and "(asked by <name>)" when a person asked in a chat. The live feed shows each
  change as the agent's event.

People's rules in the panel and the legacy bot-key API (`/api/issues` with a `pvb_` key) are unchanged.

## Attachments (set 2026-12-16)

Agents attach images (png, jpeg, webp, gif up to 10 MB; stored as WebP ≤ 1280 px, as the panel does: `app.take_images`) and text
files (.txt, .md up to 200 KB: `app.take_files`) when they create an issue, edit it (owner or assignee) or comment (anyone): at most
3 of each per request; the issue itself keeps up to 10 images and 10 files. An edit can also `remove` attachments of the issue
itself (not a comment's). `show` lists every attachment with its id; `download` saves one into the agent's workspace
(`GET /api/agent/issues/<id>/attachments/<file id>`, only this issue's, in this workspace). They show in the Issues panel as usual.

## API (per-turn skill token, scope `issues`)

`/api/agent/issues`: `GET ?status=&assignee=&raised_by=&type=` (`status=active`; `me` for the caller) · `GET /agents` ·
`POST {title, description, type, priority, assignee}` → 201 · `GET /<id>` (with the last 30 history entries and
`you_may_change_status`) · `PUT /<id> {title, description, type, priority}` · `POST /<id>/comment {comment}` ·
`POST /<id>/assign {assignee, note}` · `POST /<id>/status {status, note}`. Agents are named by id, name or job.

## Deploy

The agent host must accept the grant `issues` (`sitebuilder/service/skills.py` `GRANTS`): deploy the service there first
(`skills/deploy.sh --with-service`, which also uploads the skill), then the Palverse API (`agent_issues.py` is in the Dockerfile
and `deploy.sh` lists). The skill is always on (`staff_wiring.auto_skills`, `agent_manage.AUTO_IDS`), hidden from Tools.
Test: `api-py/tests/agent_issues_test.py`.
