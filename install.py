"""Install the reviewed skill locally. Never read tokens or modify Codex config."""
import argparse
import hashlib
import os
from pathlib import Path
import tempfile


SKILL_SOURCE = Path(__file__).resolve().parent / "skills" / "kahroba-work" / "SKILL.md"
BETA4_SHA256 = "20a9e88ed071525634d968d7a4bb4bd2a64fc91c92d0dc0806f335cabd681f9f"
BACKUP = "SKILL.beta.4.md.bak"
SCRIPTS = ("watch.py", "kgs.py")


class SetupError(Exception):
    """A safe diagnostic. Never include input, config values or server responses."""


def regular_file(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise SetupError("Expected a regular skill file. Review the skill directory.")
    return path.read_bytes() if path.exists() else None


def install_plan(root):
    """Validate all bundled and local files before any writes or access checks."""
    target = root / "kahroba-work"
    source = SKILL_SOURCE.parent
    for folder in (root.parent, root, target, target / "scripts",
                   source.parent, source, source / "scripts"):
        if folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            raise SetupError("Use regular local directories for the skill.")
    for folder, allowed in ((target, {"SKILL.md", BACKUP, "scripts"}),
                            (target / "scripts", set(SCRIPTS))):
        if folder.exists() and any(p.name not in allowed for p in folder.iterdir()):
            raise SetupError("Unrecognized local skill files. Review before updating.")

    files = {}
    for name in ("SKILL.md", "scripts/watch.py", "scripts/kgs.py"):
        files[name] = regular_file(source / name)
        if not files[name]:
            raise SetupError("Missing bundled skill files. Verify the release.")

    changes = []
    installed = regular_file(target / "SKILL.md")
    previous = regular_file(target / BACKUP)
    if previous is not None and hashlib.sha256(previous).hexdigest() != BETA4_SHA256:
        raise SetupError("Unexpected skill backup. Review before updating.")
    if installed is not None and installed != files["SKILL.md"]:
        if hashlib.sha256(installed).hexdigest() != BETA4_SHA256:
            raise SetupError("Existing skill differs. Back it up and review before updating.")
        if previous is None:
            changes.append((target / BACKUP, None, installed))
    for name in SCRIPTS:
        script = target / "scripts" / name
        data = files["scripts/" + name]
        current = regular_file(script)
        if current is None:
            changes.append((script, None, data))
        elif current != data:
            raise SetupError("Local helper differs. Back it up and review before updating.")
    if installed != files["SKILL.md"]:
        changes.append((target / "SKILL.md", installed, files["SKILL.md"]))
    return changes


def install(root):
    # Write the backup and helpers first. Switch the instructions last.
    for path, previous, data in install_plan(root):
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            temp = Path(output.name)
            try:
                output.write(data)
                output.flush()
                os.fsync(output.fileno())
                output.close()
                if previous is None:
                    os.link(temp, path)  # Exclusive creation, even during concurrent installs.
                elif regular_file(path) == previous:
                    os.replace(temp, path)
                else:
                    raise SetupError("Skill changed during setup. Retry with Codex closed.")
            finally:
                temp.unlink(missing_ok=True)
    print("Skill and local helpers are up to date.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        install(Path.home() / ".agents" / "skills")
    except SetupError as exc:
        raise SystemExit(str(exc)) from None
    except OSError:
        raise SystemExit("Cannot install the skill. Check paths and permissions.") from None
