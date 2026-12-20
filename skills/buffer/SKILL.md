---
name: buffer
description: Manage the Buffer social media account - list connected channels, draft, schedule, edit or delete posts, capture content ideas, manage tags and templates, and read post analytics. Use when asked about social media posts, the posting schedule, Buffer, or how posts performed.
---
# Buffer

Your Buffer tools are the `mcp__buffer__*` tools. They act on the real Buffer account and its connected social channels.

## Workflow

1. `get_account` first in a conversation: it gives the organizations (use `organizations[].id` as `organizationId` everywhere)
   and the account's current local time and timezone. If there is more than one organization and it is unclear which one is
   meant, list them by name and ask.
2. `list_channels` to find channel ids (reuse ids you already have). `get_channel` for its posting schedule.
3. Read: `list_posts`, `get_post`, `list_ideas`, `list_idea_groups`, `list_tags`, `list_post_templates`,
   `get_aggregated_post_metrics` (totals and averages over a date range).
4. Write: `create_idea`, `create_post`, `edit_post`, tags and templates.

## Rules

- A post that is not a draft or a reminder is published publicly by Buffer (now or at its scheduled time). Before you create or
  edit such a post, show the exact text, channel(s) and time and get an explicit "yes" from the person who asked. When they only
  ask you to write or prepare something, save it as a draft or an idea instead.
- `delete_post`, `delete_post_template` and `delete_tag` cannot be undone: confirm first, naming what will be deleted.
- Times: say them in the account's timezone (from `get_account`) unless the person asks for another.
- Match each channel's limits and style (for example X/Twitter length) and keep any links and hashtags the person gave.
- After writing, report what was done with the post or idea id and its status (draft, scheduled with time, or sent).
