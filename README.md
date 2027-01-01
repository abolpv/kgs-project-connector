# KGS Project Connector

**Kahroba Games Studio** · Public client toolkit · Staging only · `v0.1.0-beta.5`

Use Codex and the studio’s remote Model Context Protocol (MCP) service to plan work, record progress, send evidence and follow up on reviews from your development workspace. The public package contains the skill, client utilities and example settings. Access to project data requires an active project membership and its own credential.

[راهنمای فارسی](docs/quickstart.fa.md) · [Setup](docs/setup.fa.md) · [Skill](skills/kahroba-work/SKILL.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md)

## Get connected

[Download ZIP](https://github.com/abolpv/kgs-project-connector/releases/download/v0.1.0-beta.5/kgs-project-connector-v0.1.0-beta.5.zip) · [SHA256SUMS](https://github.com/abolpv/kgs-project-connector/releases/download/v0.1.0-beta.5/SHA256SUMS) · [Release](https://github.com/abolpv/kgs-project-connector/releases/tag/v0.1.0-beta.5)

No GitHub account is required. Verify the ZIP before extracting or clone the tagged revision.

```sh
git clone --branch v0.1.0-beta.5 --depth 1 https://github.com/abolpv/kgs-project-connector.git
cd kgs-project-connector
python3 setup_connector.py
```

1. In the private staging bot open `/start` → MCP / Skill → My connections. The bot automatically provisions a key per membership. Only the contractor can claim it and see it once. It remains valid until revoked while membership and access remain active.
2. Run setup with Python 3.11+ from the extracted folder. Paste only the Codex settings blocks from the Mini App. End with a single period on its own line. Keep the key in your credential manager. Have it supply the named environment variable to Codex and local utilities.
3. Restart Codex. Ask it to use `$kahroba-work` and `project_context` to verify the project, version and assignments. Keep both `apply_change` and `manifest_read` set to `approval_mode = "prompt"` in every connection.
4. Upgrading from beta.4? Paste fresh blocks from the bot for **every staging project** into setup. It upgrades unchanged beta.4 configurations, backs up the original skill and adds the manifest read prompt. Review custom changes before replacement. See the [example config](config/codex.example.toml) and [manual setup](docs/quickstart.fa.md).

Optional `python3 setup_connector.py --dry-run --check` verifies tool discovery with credentials from the environment without installing anything.

> “Check my open goals. I tested login on a phone. Draft a report without changing progress and wait for my approval.”

## Daily workflow

The full write connection offers 27 tools. A read-only connection offers `project_context`, `manifest_list` and `manifest_read`. The last one can return secrets. Respect the actions currently available on each record.

| Task | MCP tools | Effect |
| --- | --- | --- |
| Review work | `project_context` | Assignments, available work, feedback, issues, receipts and pending uploads |
| Start work | `preview_claim`, `preview_start` | Take and start available work or start an assigned item |
| Manage goals | `preview_goal`, `preview_edit_goal`, `preview_delete_goal` | Create, edit or cancel an eligible goal |
| Manage steps | `preview_subgoal`, `preview_edit_subgoal`, `preview_delete_subgoal` | Add, rename or remove one checklist entry |
| Check a step | `preview_check`, `preview_uncheck` | Mark done or reopen without changing goal progress |
| Record work | `preview_report`, `preview_edit_report`, `preview_delete_report` | Report activity, correct your wording or withdraw your report |
| Blockers and review | `preview_block`, `preview_review`, `preview_edit_request`, `preview_delete_request` | Open a request, amend or withdraw your own open request |
| Report bugs | `preview_issue`, `preview_edit_issue`, `preview_delete_issue` | Propose a defect, amend or withdraw your own pending suggestion |
| Files | `preview_attachment`, `preview_build` | Attach a pending file to a new report or register a document as a build |
| Project manifest | `manifest_list`, `manifest_read`, `preview_manifest_add` | List names, retrieve one approved value or propose a new key |
| Confirm | `apply_change` | Submit one approved preview and obtain an audit receipt |

Use `version`, `item` and `limit` to focus a query. Page assigned and available work independently with `after` and `after_available`. Project creation, name, package, permissions, signing and publication remain outside the connector.

## Approval and recovery

- Review each preview with its exact project, target, progress, phase and notification effects. Wait for explicit approval before applying. Each deletion needs separate confirmation from the contractor. The client then sends the matching `confirm_delete` from that preview with its ticket. The server validates the pair. Human consent depends on the client.
- Editing or withdrawing a report preserves its recorded percentage, attached files and audit history. To correct a percentage, submit a new report. Decreases on eligible started work require a reason.
- After ten minutes or a state change, refresh context and obtain fresh approval. For a lost response retry the **same ticket** with the same arguments, then check receipts. Avoid duplicates. Stop on a project mismatch.

## Files and manifest

Run these examples individually in an interactive terminal from the extracted package. Replace the sample server with the name in your settings. Use an approved file, a key name and a fresh private destination outside the repository.

```sh
python3 skills/kahroba-work/scripts/kgs.py --server kahroba_stage_42 upload FILE
python3 skills/kahroba-work/scripts/kgs.py --server kahroba_stage_42 manifest-read NAME --out NEW_PATH
python3 skills/kahroba-work/scripts/kgs.py --server kahroba_stage_42 manifest-add NAME
```

**Files** — Confirm the binary transfer before uploading. The bytes go directly to the server. Refresh `project_context`, match the entry in `pending_uploads`, then preview and approve its use. Direct uploads are limited to 20,000,000 bytes or the smaller server limit. Up to eight pending uploads per project and contributor remain available for two hours. Registering a build may invalidate release approval.

**Telegram alternative** — Start `/attach` to queue a file for MCP or `/build` to complete the build submission in Telegram. Send the file within two hours. In a group, reply to the specific bot prompt. Choose the project and follow the prompts. Use `/cancel` to stop. Ordinary group media does not start an upload.

**Manifest** — Get explicit permission for the exact project and key on every read. A direct tool response includes the value, so use the local helper to keep it out of the model transcript. Approve in the terminal and enter new values at the hidden input. Never paste values into chat, command arguments, reports or logs. Only the owner can edit or delete existing entries through the owner’s bot or panel, including entries created by a contractor.

## Optional local monitoring

[watch.py](docs/watch.fa.md) counts local file changes while running. It works without Git or a network connection. Review actual evidence and tests before proposing work. Monitoring never submits reports.

© Kahroba Games Studio. All rights reserved.
