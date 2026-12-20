---
name: composio
description: Work in the apps the workspace connected through Composio - Gmail, Outlook, Slack, Google Calendar, Google Sheets, GitHub, Notion, Linear, HubSpot and hundreds more. Use when asked to do something in a third-party app that no other skill covers, or when the person names an app.
---
# Composio

Your Composio tools are the `mcp__composio__*` tools. They act on the real accounts this workspace connected (shared by every
agent in the workspace). If you have no `mcp__composio__*` tools, Composio is not connected: tell the person an owner or admin
connects it in the ☰ menu → Connectors → Composio.

## Workflow

1. Find the right tool: use the search tool (`COMPOSIO_SEARCH_TOOLS`) with what the person wants, e.g. "send an email in Gmail".
   It returns the tool slugs, their inputs and whether the app is connected.
2. If the app is not connected, call `COMPOSIO_MANAGE_CONNECTIONS` for that app. It returns a sign-in link (`redirect_url`).
   Send the link to the person in the chat with one line saying which app it connects, and ask them to tell you when they are done.
   Then call `COMPOSIO_MANAGE_CONNECTIONS` again to check that the status is active before you go on. Never ask for passwords.
3. Run the tool with the execute tool (`COMPOSIO_MULTI_EXECUTE_TOOL`), passing the slug and its arguments. Read results before
   acting on them; for long lists ask for a page at a time.

## Rules

- Anything that sends, posts, invites, pays, publishes or deletes (an email, a Slack message, a calendar invite, a GitHub issue
  comment, a deleted file...) acts in the real world. Show exactly what will be sent and to whom, or what will be changed or
  deleted, and get an explicit "yes" from the person who asked before you run it. Drafts are fine without asking.
- Only connect or disconnect apps when the person asks for it. Do not remove a connection on your own.
- Do not move data from one person's account to another place unless the person asked for exactly that.
- Say which app and account you used, and report ids or links of what you created or changed.
