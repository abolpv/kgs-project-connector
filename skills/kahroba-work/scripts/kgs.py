"""Local helper for explicit binary uploads and manifest I/O outside model transcripts."""
import argparse
import getpass
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import stat
import sys
import warnings
from urllib.parse import quote, urlsplit

if sys.version_info < (3, 11):
    raise SystemExit("Use Python 3.11 or newer.")
import tomllib

PIN = "5a7069231060b292a17aaebf86a8dd5bc979615c96fa7ec011a5bb2cbb47ed73"
LIMIT = 20_000_000


class Stop(Exception):
    """Fixed diagnostics only."""


def require(ok, message="Request failed. Check project access and review the last receipt before retrying."):
    if not ok:
        raise Stop(message)


class Project:
    def __init__(self, name):
        match = re.fullmatch(r"kahroba_stage_([1-9][0-9]{0,18})", name)
        require(match, "Choose the staging server from your setup.")
        home = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex")
        with (home / "config.toml").open("rb") as stream:
            config = tomllib.load(stream)["mcp_servers"][name]
        env = f"KAHROBA_STAGE_{match[1]}_TOKEN"
        url = config["url"]
        require(config["bearer_token_env_var"] == env and hashlib.sha256(url.encode()).hexdigest() == PIN,
                "Unrecognized staging configuration. Update from the official package.")
        require(all(config["tools"][key]["approval_mode"] == "prompt"
                    for key in ("apply_change", "manifest_read")), "Enable approval prompts in setup.")
        self.url = urlsplit(url)
        self.token = os.environ.get(env, "")
        require(re.fullmatch(r"kgpm_[A-Za-z0-9_-]{43}", self.token), "Set the project token in your environment.")

    def post(self, suffix, body, headers):
        conn = http.client.HTTPSConnection(self.url.hostname, self.url.port, timeout=90)
        try:
            conn.request("POST", self.url.path + suffix, body, {
                "Authorization": "Bearer " + self.token, "Accept": "application/json", **headers})
            reply = conn.getresponse()
            require(reply.status in (200, 201))
            data = reply.read(65537)
            require(len(data) <= 65536)
            return json.loads(data)
        finally:
            conn.close()

    def call(self, tool, **args):
        message = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=tool, arguments=args))
        result = self.post("", json.dumps(message, ensure_ascii=False).encode(),
                           {"Content-Type": "application/json"})["result"]
        require(not result.get("isError"))
        return json.loads(result["content"][0]["text"])


def approve(prompt):
    require(sys.stdin.isatty() and sys.stderr.isatty(), "Run in an interactive terminal.")
    print(prompt, file=sys.stderr)
    require(input("Type YES to continue: ") == "YES", "Cancelled.")


def upload(project, name, path):
    path = path.absolute()
    require(path.as_posix().isprintable() and not any(p.is_symlink() for p in [path, *path.parents]),
            "Select a regular local file without links.")
    require(not any(p.startswith(".") or p.lower() in {"serverprofile", "credentials", "id_rsa", "id_ed25519"}
                    for p in path.parts) and
            not re.search(r"(?i)\.(jks|keystore|p12|pfx|key|pem|env)(\.|$)", path.name),
            "Private files and signing material are not uploadable.")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0)), "rb") as stream:
        meta = os.fstat(stream.fileno())
        require(stat.S_ISREG(meta.st_mode) and 0 < meta.st_size <= LIMIT, "Select a file of 1–20,000,000 bytes.")
        data = stream.read(LIMIT + 1)
    require(len(data) == meta.st_size)
    digest = hashlib.sha256(data).hexdigest()
    approve(f"Upload only {path} ({len(data)} bytes) to {name}? Check contents for secrets first.")
    result = project.post("upload/", data, {"Content-Type": "application/octet-stream",
                                          "X-File-Name": quote(path.name, safe=""), "X-File-SHA256": digest})
    require(result["sha256"] == digest and result["size"] == len(data) and type(result["upload"]) is int)
    print(json.dumps(dict(upload=result["upload"], size=len(data), sha256=digest)))


def manifest(project, server, name, out=None):
    require(re.fullmatch("[A-Za-z_][A-Za-z0-9_]{0,63}", name), "Check variable name.")
    if out is not None:
        path = out.absolute()
        require(path.as_posix().isprintable() and not any(p.is_symlink() for p in path.parents))
        approve(f"Read {name} from {server} into NEW private file {path}? Keep it outside repositories.")
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as target:
            try:
                item = project.call("manifest_read", name=name)
                require(item["name"] == name)
                target.write(item["value"].encode())
                target.flush()
            except BaseException:
                path.unlink(missing_ok=True)
                raise
        print("Private file created.")
    else:
        approve(f"Send a new value of {name} to {server} for preview? Only the owner can change it later.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            value = getpass.getpass("Value (hidden): ")
        require(value.strip() and len(value.encode()) <= 3000, "Expected 1–3000 bytes.")
        draft = project.call("preview_manifest_add", name=name, value=value)
        require(draft["operation"] == "preview_manifest_add" and draft["arguments"] == {"name": name})
        approve(f"Commit new variable {name} to {server}?")
        receipt = project.call("apply_change", ticket=draft["ticket"])
        require(receipt["name"] == name and type(receipt["audit"]) is int)
        print("Created. Receipt", receipt["audit"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", required=True)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("upload").add_argument("file", type=Path)
    read = sub.add_parser("manifest-read")
    read.add_argument("name")
    read.add_argument("--out", type=Path, required=True)
    sub.add_parser("manifest-add").add_argument("name")
    args = parser.parse_args()
    project = Project(args.server)
    if args.cmd == "upload":
        upload(project, args.server, args.file)
    else:
        manifest(project, args.server, args.name, getattr(args, "out", None))


if __name__ == "__main__":
    try:
        main()
    except Stop as exc:
        raise SystemExit(str(exc)) from None
    except (Exception, KeyboardInterrupt):
        raise SystemExit("Operation interrupted. Check setup, access, local file and receipts.") from None
