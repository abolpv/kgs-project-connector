"""Install the reviewed skill locally. Never read tokens or modify Codex config."""
import argparse
import shutil
from pathlib import Path

def install(root):
    source = Path(__file__).resolve().parent / "skills" / "kahroba-work" / "SKILL.md"
    target = root / "kahroba-work"
    if not source.is_file() or source.is_symlink():
        raise SystemExit("Missing bundled skill")
    if target.exists() or target.is_symlink():
        raise SystemExit("Already installed. Review and back up the existing skill before updating.")
    target.mkdir(parents=True, exist_ok=False)
    with (target / "SKILL.md").open("xb") as output, source.open("rb") as stream:
        shutil.copyfileobj(stream, output)
    print("Installed", target)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    install(Path.home() / ".agents" / "skills")
