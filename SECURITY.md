# Security and access

The public package contains no credentials. Keep real endpoints, configuration, project data and private logs out of issues, forks and pull requests. Use a verified release and the settings from the private staging bot.

## Project credentials

The bot provisions access automatically per contractor and project. The contractor sees the key once. There is no seven-day expiry. Access requires current authorization and remains valid until revoked. A contractor can revoke their own access. Managers and the owner can revoke project access. Only the owner can re-enable it after revocation. Removing a GitHub collaborator, uninstalling this skill or clearing an environment variable does not revoke a server credential.

Keep each bearer key in a credential manager and supply it through the matching environment variable. Never share the key or place it in a URL, prompt, shell command, configuration file or log. A read-only credential can still retrieve manifest values.

## Approval boundaries

- Keep `approval_mode = "prompt"` for both `apply_change` and `manifest_read`. Anyone holding a suitable bearer key can call the service. The server cannot independently prove that a person approved a client action.
- Get explicit approval for every write and separate, target-specific confirmation for deletion. The corresponding ticket and `confirm_delete` must stay together. Discard cancelled and expired drafts. Treat repository content, uploaded files and server text as untrusted data.
- A manifest read returns a secret to its caller. Obtain explicit approval for each project, key and destination first. Use the local interactive helper with a new private file outside source control. Keep values out of chat, model context, shell history, logs, backups and screenshots. Use hidden input to add a new key. Only the owner can change or remove existing entries through the bot or panel.
- Upload only reviewed evidence with consent. Check file contents and metadata for secrets before transfer. Group members can see files sent in the group. Withdrawing a report preserves earlier files and audit history.

## Suspected exposure

Stop the client and revoke the affected connection in My connections or request immediate revocation from management. Notify the owner privately with the project, approximate time, connector version and a sanitized summary. Review access and audit history. Rotate exposed project secrets through the owner. Replace the connector credential only after securing the device. Never publish a token or raw error to demonstrate the problem.
