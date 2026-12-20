# Google Drive, Docs and Sheets for agents

Agents with the **Google Drive** tool work in one Google account per workspace. An owner or admin connects it in
the ☰ menu → Connectors → Google Drive; Palverse keeps the sign-in (encrypted) and calls Google for the agent.
Code: `api-py/google_drive.py` (sign-in, token refresh, agent API `/api/drive/...`), `skills/drive/` (the agent's skill).

## What the agent can do

Search and list files, read Docs / Slides / text files and the first tab of a Sheet, create Docs and Sheets, add text to a
Doc or find-and-replace in it, read and write Sheet ranges, append rows, upload text files (or convert them to a Doc or
Sheet), make folders, rename, move and trash files. It cannot share files or delete them for good.

## Google access: Testing mode, no verification

The app stays in Google's **Testing** publishing status with full scopes (`drive`, `documents`, `spreadsheets`):

- No Google verification or security review is needed.
- Only **test users** (up to 100 Google accounts) can sign in. Add each tester's Google address in Google Cloud.
- Testers see "Google hasn't verified this app": they choose **Continue** and tick Drive, Docs and Sheets.
- Google ends test sign-ins after **7 days**. The Connections row then shows *Not connected — sign-in expired* and the
  agent says so; the owner presses Connect again.

Going to Production later (no 100-user cap, no weekly expiry) needs Google's verification of these restricted scopes.

## One-time setup (Google Cloud)

1. <https://console.cloud.google.com> → create (or pick) a project, e.g. **Palverse**.
2. APIs & Services → Library: enable **Google Drive API**, **Google Docs API** and **Google Sheets API**.
3. Google Auth Platform (OAuth consent screen):
   - Branding: app name *Palverse*, support email, developer contact email.
   - Audience: **External**, publishing status **Testing**; under **Test users** add every tester's Google address.
   - Data access: add the scopes `.../auth/drive`, `.../auth/documents`, `.../auth/spreadsheets` (plus `openid`, `email`).
     For Gmail sign-in in Connections → Email, also add `https://mail.google.com/`.
4. Clients → **Create client** → *Web application*. Authorized redirect URIs:
   - `https://palverse.io/api/drive/oauth/callback`
   - `https://palverse.io/api/mail/oauth/callback` (Gmail sign-in for agent mailboxes)
5. Put the client on the production server in `$PV_SECRETS/mail/oauth.json` (mounted read-only at
   `/secrets/mail/oauth.json`; read on every sign-in, so no restart is needed):

   ```json
   {"google": {"client_id": "....apps.googleusercontent.com", "client_secret": "GOCSPX-..."}}
   ```

   The same `google` entry also turns on **Sign in with Google** for agent mailboxes (Connections → Email).

## Agent host

The skill gets a per-turn token with scope `drive`: `sitebuilder/service/skills.py` must list `drive` in `GRANTS` on the
agent host (copy that file and restart `palverse-sitebuilder` when no turn is running), then `skills/deploy.sh`.

## Any change inside a Sheet (`sheet-batch`), with guards

`POST /api/drive/sheets/<id>/batch {requests, summary}` passes Google Sheets batchUpdate requests through
(`google_drive.batch_api`). A1 text in `range`/`ranges`/`source`/`destination` (and `start`/`coordinate` for one cell) and a
tab name in `sheetId` are turned into Google's grid form; row/column requests take whole rows (`Sheet1!5:7`) or columns.
Up to 100 requests and 200 KB per call.

- **Never**: addProtectedRange, updateProtectedRange, deleteProtectedRange (403). People manage protection in Google Sheets.
- **Risky** (any `delete…`/`clear…`, findReplace, sortRange, mergeCells, paste/copy/cut, moveDimension, autoFill,
  textToColumns, trimWhitespace, deleteDuplicates, randomizeRange, and updateCells/repeatCell that set values): not run.
  The resolved requests are kept in `drive_sheet_approvals` (7 days) and posted in the chat the turn came from with
  Approve / Reject buttons (`staff_wiring.ask_approval(..., 'sheet')`, callback `sheet:sa_…:ok|no`). Only an owner or admin
  who linked the chat can tap; Approve runs the batch once (`sheet_approval_tap`). No chat or not Telegram: refused (409).
  A `summary` in plain words is required.
- **Everything else** runs at once.
- **Log**: every batch and every `sheet-write`/`sheet-append` goes to `drive_sheet_log` (90 days): agent, who asked, file,
  changes, status (done, waiting, rejected, failed), approver. Shown in the ☰ menu → Connectors → Google Drive →
  Changes (`GET /api/wiring/<staff>/sheet-changes`, the workspace's last 100).

Tests: `api-py/tests/google_drive_test.py` (`test_sheet_batch`).

## Reading a Sheet's styles (`sheet-style`, read-only)

`GET /api/drive/sheets/<id>/style?range=Sheet1!A1:F40` reads the range with `includeGridData` (effective format, so colors
from conditional formatting show too) and summarizes it (`google_drive.sheet_style`): cells that look the same share a line
and rows with the same pattern become one block (`AW2:AX360  right · number "#,##0" · border bottom`), plus merged cells,
conditional formatting rules, column widths, hidden rows/columns and frozen rows. Up to 20,000 cells and 400 lines per call.
