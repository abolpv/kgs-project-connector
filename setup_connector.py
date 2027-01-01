"""Install the KGS skill and merge staging Codex settings pasted on stdin."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlsplit

if sys.version_info < (3, 11):
    raise SystemExit("Use Python 3.11+ or follow docs/quickstart.fa.md for manual setup.")

import tomllib
from install import install

# Pin the entire URL, including HTTPS, port and path. Keep internal endpoints
# out of the public distribution. A host migration needs a reviewed release.
STAGE_URL_DIGESTS = {
    "5a7069231060b292a17aaebf86a8dd5bc979615c96fa7ec011a5bb2cbb47ed73",
}
SKILL_SOURCE = Path(__file__).resolve().parent / "skills" / "kahroba-work" / "SKILL.md"
MAX_INPUT = 64 * 1024


class SetupError(Exception):
    """A safe diagnostic. Never include input, config values or server responses."""


def parse_toml(data):
    try:
        return tomllib.loads(data.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        raise SetupError("Invalid TOML. Check the panel blocks and existing config.") from None


def read_blocks(stream):
    data = bytearray()
    while line := stream.readline(MAX_INPUT + 1):
        if line.strip() == b".":
            break
        data.extend(line)
        if len(data) > MAX_INPUT:
            raise SetupError("Input is too long. Paste only the Codex settings.")
    document = parse_toml(data)
    servers = document.get("mcp_servers")
    if set(document) != {"mcp_servers"} or not isinstance(servers, dict) or not servers:
        raise SetupError("Paste one or more complete staging MCP blocks from the Mini App.")
    for name, fields in servers.items():
        match = re.fullmatch(r"kahroba_stage_([1-9][0-9]{0,18})", name)
        if not match or not isinstance(fields, dict):
            raise SetupError("Invalid staging connection name.")
        url = fields.get("url")
        if (not isinstance(url, str) or not url.startswith("https://")
                or hashlib.sha256(url.encode()).hexdigest() not in STAGE_URL_DIGESTS):
            raise SetupError("Unrecognized staging URL. Verify the release and panel.")
        if fields != {
            "url": url,
            "bearer_token_env_var": f"KAHROBA_STAGE_{match[1]}_TOKEN",
            "default_tools_approval_mode": "auto",
            "tools": {"apply_change": {"approval_mode": "prompt"}},
        }:
            raise SetupError("Use the exact panel settings with apply_change approval set to prompt.")
    return servers


def merge(original, servers):
    config = parse_toml(original)
    existing = config.get("mcp_servers", {})
    if not isinstance(existing, dict) or not all(isinstance(s, dict) for s in existing.values()):
        raise SetupError("Unexpected mcp_servers in config. Review it manually.")
    additions = []
    for name, fields in servers.items():
        env = fields["bearer_token_env_var"]
        for other, current in existing.items():
            if other == name and current == fields:
                continue
            if other.casefold() == name or str(current.get("bearer_token_env_var", "")).upper() == env:
                raise SetupError(f"Conflicting server or environment variable for {name}. Review config.")
        if name not in existing:
            # Rebuild only approved fields. Do not copy arbitrary pasted text or comments.
            additions.append(
                f'[mcp_servers.{name}]\n'
                f'url = "{fields["url"]}"\n'
                f'bearer_token_env_var = "{env}"\n'
                'default_tools_approval_mode = "auto"\n'
                f'[mcp_servers.{name}.tools.apply_change]\n'
                'approval_mode = "prompt"\n'
            )
    if not additions:
        return original
    newline = "\r\n" if b"\r\n" in original else "\n"
    extra = "\n".join(additions).replace("\n", newline).encode()
    result = original + (newline.encode() if original else b"") + extra
    config["mcp_servers"] = {**existing, **servers}
    if parse_toml(result) != config:
        raise SetupError("Unable to preserve existing settings. Review config.")
    return result


def read_config(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise SetupError("Expected a regular Codex config file.")
    return path.read_bytes() if path.exists() else None


def save_config(path, original, updated):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
        temp = Path(output.name)
        try:
            output.write(updated)
            output.flush()
            os.fsync(output.fileno())
            output.close()
            if read_config(path) != original:
                raise SetupError("Config changed during setup. Retry with Codex closed.")
            if original is None:
                os.link(temp, path)
            else:
                os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def check_tools(fields):
    env = fields["bearer_token_env_var"]
    token = os.environ.get(env, "")
    if not re.fullmatch(r"[!-~]{1,4096}", token):
        raise SetupError(f"Load {env} from a credential manager before --check.")
    endpoint = urlsplit(fields["url"])
    # HTTPSConnection verifies TLS certificates and does not follow redirects.
    client = http.client.HTTPSConnection(endpoint.hostname, endpoint.port, timeout=10)
    try:
        client.request(
            "POST", endpoint.path,
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}),
            {"Accept": "application/json, text/event-stream", "Content-Type": "application/json",
             "Authorization": "Bearer " + token},
        )
        response = client.getresponse()
        if response.status != 200:
            raise SetupError(f"Staging check failed (HTTP {response.status}). Verify access.")
        data = response.read(262145)
        if len(data) > 262144:
            raise SetupError("Staging returned an oversized tool list.")
        message = json.loads(data)
        if message["jsonrpc"] != "2.0" or message["id"] != 1 or "error" in message:
            raise SetupError("Staging rejected the tools/list request.")
        tools = message["result"]["tools"]
        if not isinstance(tools, list) or not all(isinstance(item["name"], str) for item in tools):
            raise SetupError("Invalid staging tool list.")
        names = {item["name"] for item in tools}
        if "project_context" not in names:
            raise SetupError("Staging did not return project_context.")
        return "project_context available, " + ("apply_change available" if "apply_change" in names
                                               else "no apply_change")
    except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, RecursionError):
        raise SetupError("Cannot verify staging. Check connectivity and credential validity.") from None
    finally:
        client.close()


def run(stream, config_dir, skill_root, *, check=False, dry_run=False):
    servers = read_blocks(stream)
    path = config_dir / "config.toml"
    skill = skill_root / "kahroba-work" / "SKILL.md"
    for directory in (config_dir, skill_root.parent, skill_root, skill.parent):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise SetupError("Use regular local directories for the Codex config and skill.")
    if SKILL_SOURCE.is_symlink() or not SKILL_SOURCE.is_file():
        raise SetupError("Missing bundled skill. Verify the release.")
    installed = skill.parent.exists()
    if installed and (skill.is_symlink() or not skill.is_file()
                      or skill.read_bytes() != SKILL_SOURCE.read_bytes()):
        raise SetupError("Existing skill differs. Back it up and review the release before updating.")
    original = read_config(path)
    updated = merge(original or b"", servers)
    for name, fields in servers.items():
        if check:
            print(name, check_tools(fields))
        else:
            print(name, "settings validated")
    if dry_run:
        print("Dry run complete. No files changed.")
        return
    if not installed:
        install(skill_root)
    if original != updated:
        save_config(path, original, updated)
        print("Updated Codex settings.")
    else:
        print("Codex settings already match.")
    print("Load each project variable before starting Codex. Verify project_context.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify tools/list using environment credentials")
    parser.add_argument("--dry-run", action="store_true", help="Validate without writing files")
    args = parser.parse_args()
    if sys.stdin.isatty():
        print("Paste only the Codex TOML blocks. Never paste tokens. End with a dot on its own line.")
    home = Path.home()
    config_dir = Path(os.environ.get("CODEX_HOME") or home / ".codex").expanduser()
    if not config_dir.is_absolute():
        raise SystemExit("CODEX_HOME must be absolute.")
    try:
        run(sys.stdin.buffer, config_dir, home / ".agents" / "skills",
            check=args.check, dry_run=args.dry_run)
    except SetupError as exc:
        raise SystemExit(str(exc)) from None
    except OSError:
        raise SystemExit("Cannot read or write setup files. Check paths and permissions.") from None


if __name__ == "__main__":
    main()
