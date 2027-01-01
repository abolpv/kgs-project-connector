# Security and access

This repository and its history are public. Never submit credentials, project data or internal endpoints, even in closed issues, forks or pull requests.

Use a separate credential per person and project. Start with read-only access. A write-enabled bearer token allows the holder to submit changes directly, so keep the client approval prompt enabled and never share a credential. The staging pilot does not provide independent proof of human approval.

If you suspect exposure, stop the client and contact the project owner privately for immediate revocation. Share the project, approximate time, connector version and a sanitized description. Never paste the token, session data, code, local configuration or raw logs in a GitHub issue.

Removing a collaborator from GitHub does not revoke an MCP credential. Revoke the server grant separately and review the audit history. Replace the token only after the affected device is secure.
