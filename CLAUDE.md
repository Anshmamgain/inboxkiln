# Inboxkiln

This repo builds cold email infrastructure on Google Workspace, end to end, with no mailbox logins.

When the person asks for anything about cold email inboxes, sending domains, warm-up or the mail bridge,
follow `.claude/skills/inboxkiln/SKILL.md` phase by phase. The CLI is `python3 kiln.py -h`.

Non-negotiable:
- Never buy domains or add Workspace seats without showing the total and getting an explicit yes.
- Never print, paste or commit keys, passwords, `sa.json`, CSVs, the bridge config or its token cache.
- Never speed up user creation below one user every 40 minutes.
