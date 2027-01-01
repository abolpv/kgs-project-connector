# KGS Project Connector

**Kahroba Games Studio** · Public client toolkit · Staging only · `v0.1.0-beta.4`

Use Codex to review assigned work, propose updates and record approved changes in KGS Project Manager. The connector pairs a reusable skill with the studio’s remote Model Context Protocol (MCP) service.

[راهنمای فارسی](docs/quickstart.fa.md) · [Codex configuration](config/codex.example.toml) · [Skill instructions](skills/kahroba-work/SKILL.md)

## Quick start

No GitHub account is required. [Download the ZIP](https://github.com/abolpv/kgs-project-connector/releases/download/v0.1.0-beta.4/kgs-project-connector-v0.1.0-beta.4.zip) and [checksums](https://github.com/abolpv/kgs-project-connector/releases/download/v0.1.0-beta.4/SHA256SUMS) from the [approved beta](https://github.com/abolpv/kgs-project-connector/releases/tag/v0.1.0-beta.4) or clone the tagged revision.

```sh
git clone --branch v0.1.0-beta.4 --depth 1 https://github.com/abolpv/kgs-project-connector.git
cd kgs-project-connector
```

**Guided installation** — With Python 3.11+, run `python3 setup_connector.py` to install the skill and merge one or more project configurations. Paste only the settings blocks from the Mini App. The optional `--dry-run --check` reads tool names using credentials in the environment. [Setup guide in Persian](docs/setup.fa.md).

### Manual installation

1. Open the staging bot privately. Choose /start → MCP / Skill → My connections. The owner grants access per project. Claim your key once within 24 hours. Each key lasts seven days unless revoked earlier.
2. Copy [kahroba-work](skills/kahroba-work/) into `~/.agents/skills/`. Alternatively run `python3 install.py` from the extracted directory. It refuses to overwrite an existing skill.
3. Copy the project-specific settings from the Mini App into `~/.codex/config.toml`. The [template](config/codex.example.toml) is illustrative. Load the exact environment variable shown by the Mini App from your credential manager before launching Codex. Never put its value in the file.
4. Open the project workspace and ask Codex to run `project_context`. Check the project, version and assignments before proposing updates.

> **First session**
> “Use $kahroba-work to check my assigned goals. I tested the login flow on a phone. Draft a report without changing progress. Show me the preview and wait for approval.”

## Daily workflow

| Intent | MCP tool | Result |
| --- | --- | --- |
| Review assignments | `project_context` | Assigned and open work, allowed actions, reports, review replies, issue decisions and receipts |
| Plan work | `preview_goal`, `preview_subgoal` | A proposed goal or checklist entry |
| Accept an open task | `preview_claim` | Assign to yourself and start |
| Edit work | `preview_edit_goal`, `preview_edit_subgoal` | Goal title, optional details or checklist title |
| Propose a bug | `preview_issue` | A suggestion for manager review |
| Start or check off work | `preview_start`, `preview_check` | A proposed status change |
| Record activity | `preview_report` | A written update with an optional percentage |
| Ask for help | `preview_block`, `preview_review` | A blocker or review request |
| Commit a reviewed change | `apply_change` | An audit receipt and updated state |

Use `version`, `item` and `limit` to focus a query. Page assigned and available work separately using `after` and `after_available`.

Read-only grants expose only `project_context`. Write access remains subject to team membership, project permissions and workflow rules. Checking off a checklist entry does not increase goal progress.

## Approval and recovery

Preview one change at a time. Review the project, item, message, progress and potential notifications. Keep the Codex prompt enabled for `apply_change`. The pilot relies on the client for human approval. The server checks ticket validity and permissions.

- **Expired preview** — Refresh context and request a new preview after ten minutes.
- **Interrupted submission** — Retry the same ticket to retrieve its receipt. Check the current state before preparing a new submission.
- **Wrong project or denied access** — Stop and confirm the credential with the owner. Use a separate server name and environment variable for each project.

## Data handling

See the [access and incident guide](SECURITY.md) for revocation steps.

Keep credentials, source code, patches, private logs and manifest values out of tool arguments, issues and commits. Use local Git history as evidence when available. Send only a reviewed summary. Report suspected credential exposure privately to the owner and request revocation.

## Scope and updates

This repository distributes client instructions and configuration examples. The service, database and signing infrastructure stay on the studio server. Background GitHub synchronization, APK signing, publication and role administration are outside this pilot.

Use an approved release tag and review the [changelog](CHANGELOG.md) before updating. Installed copies require a manual update.

© Kahroba Games Studio. All rights reserved.
