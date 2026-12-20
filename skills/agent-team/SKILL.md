---
name: agent-team
description: As the Business Owner agent, see the workspace's AI team and add a new agent (name, job, brain, tools, instructions), then connect its own Telegram bot through a secure link. Use when asked to hire, create, add or set up another agent or assistant, or who is on the team.
---
# The AI team

Run `python3 {dir}/team.py <command>`.

| Command | Does |
|---|---|
| `list` | Every agent in the workspace: id, name, job, brain yes/no, tools, Telegram bot |
| `add --name N [--role JOB] [--tools ID …] [--brain BRAIN_ID] [--instructions-file PATH]` | A new agent. Without `--brain` it gets your brain (from the Brain Pool) |
| `telegram ID` | A secure link where the person enters the new agent's Telegram bot token (from @BotFather) |

## How to add an agent

1. Agree with the person (owner or admin only, Palverse checks): its **name** (a person's name, e.g. "Mia"), its **job**
   ("Sales Assistant"), which **tools** it needs (the agent-tools skill's `status` lists the skill ids; Shell is always on)
   and what it should do. Repeat it back and get a "yes".
2. Write its instructions in a file in your workspace (who it is, its job, tone, language, what needs the person's "yes"),
   then run `add … --instructions-file that-file`.
3. For Telegram: tell the person to open @BotFather, send `/newbot`, pick a name and a username, then run `telegram ID` and
   send them the link. They paste the bot token **on that page, never in this chat**. The page then shows the link to open the
   new bot and press Start.
4. Report what was done (the `notes`), e.g. that a brain could not be assigned and why.

## Rules

- Never ask for or accept a bot token, password or key in the chat: use the secure link.
- The workspace's plan limits the number of agents; if `add` says the limit is reached, tell the person (upgrade in Palverse).
- You cannot delete or rename agents from the chat: that is in Palverse → AI Staffs.
