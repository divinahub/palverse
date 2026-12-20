# Tools: the AI staff are tools of your agents (2026-12-14)

The Marketplace's AI staff (Website Builder, Customer Insights, Video Maker, Video Transcriber) are now **apps** a workspace turns on
and **tools** any of its agents can be given. Nothing is charged: the apps are free and the work runs on the workspace's own brains
and AI keys. The **Facebook Post Writer is retired**: agents post with the Buffer and Images tools.

## Apps and tools

| App (⚙ → 🧰 Tools) | Tools an agent can be given | What the tool does |
|---|---|---|
| 🌐 Website Builder | `website` | own websites, edit them in the agent's workspace, publish after the checks |
| 🔎 Customer Insights | `insights` | read customer needs and what people asked; **the holder writes the proposals** |
| 🎬 Video Maker | `video-maker`, `images`, `speech` | draft videos, AI pictures, voice clips (the workspace's own AI and voice keys) |
| 📝 Video Transcriber | `transcriber` | start and read transcripts of short public videos |

- **Turning an app on** creates no agent. The Website Builder and Customer Insights panels ask which agent gets the tool (it needs a
  brain), or offer to add the classic agent (Wren, Iris) for it. Video Maker and the Transcriber just turn on.
- **Turning an app off** stops its panel and its tools; agents, websites, needs, videos and transcripts stay.
- **Giving a tool**: Staff → the agent → Tools. A tool whose app is off answers "turned off" when the agent uses it.
- Agents hired for an app before (Wren, Iris, Juno...) stay as ordinary agents. They can be deleted like any agent, except one that
  still owns websites (hand them to another agent first).
- Tools do not count toward any plan limit. Agents still count as agents.

## Websites: one owner agent each

- Every website has one **owner** (`sb_sites.owner`): the only agent that edits and publishes it, in the panel, from an Issue
  assigned to it, or in its Telegram chat. Agents that may own websites: those given the `website` tool, current owners, and the
  workspace's former Website Builder.
- A new website takes the only such agent, or the one picked in the New website popup. The owner can be changed on the website
  card; the new owner's next session moves the source into its workspace (`site_sessions.adopt`). Not while a request runs.
- A website from before has no `owner` field: its former Website Builder (the oldest hire's bot) owns it. On start-up the server
  writes that owner down (`tools_migrate`, idempotent) and ticks the `website` tool for that agent (and `insights` for Iris).
- The agent host already pins each site to one tenant and one staff (`/sites/<site>/owner.json`) and checks it on publish.

## Customer Insights: who speaks for it

`in_hire_of(T)['bot']` is the agent that holds the `insights` tool (the first by id when several do), else the agent hired for it
before (Iris). That agent writes the proposals and feed posts. With nobody to speak for it, collection pauses.

## Code

- `api-py/app.py`: `APP_TOOLS`, `tool_agents`, `grant_tool`, `tenant_agents`, `tools_migrate`; websites `sb_site_owner`,
  `sb_owned`, `sb_builders` (used by `sb_api`, `sb_submit`, `sb_panel_build`, `sb_issues`, `sb_telegram_request`, `sb_brain_publish`,
  `sb_chat_reply`, `staff_impact`, `fire_custom_agent`); Insights `in_hire_of`, `in_author`, `in_agent_api`; `fp_api` answers 410.
- `api-py/transcript_agent.py` `agent_api`; `api-py/staff_wiring.py` `WEBSITE_TOOL` (the Website Builder in the tool catalog).
- Skills `skills/insights/`, `skills/transcriber/` (scopes `insights`, `transcripts` in `sitebuilder/service/skills.py` GRANTS).
- Frontend: `market.js` (Tools catalog), `sitebuilder.js` / `sitebuilder-list.mjs` (owners), `insights.js`, `videomaker.js`,
  `transcriber.js`; `fbpost.js` removed.
- Tests: `api-py/tests/tools_model_test.py`, `frontend/src/sitebuilder-list.test.mjs`.
