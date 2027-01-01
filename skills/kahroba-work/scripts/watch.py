"""Watch local source metadata for a bounded session. Emit counts only on stdout."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import time


MAX_ENTRIES = 100_000
SOURCE = {
    ".gd", ".gdshader", ".tscn", ".tres", ".cs", ".shader", ".unity", ".prefab",
    ".py", ".rb", ".ts", ".tsx", ".js", ".jsx", ".dart", ".java", ".kt", ".swift",
    ".rs", ".go", ".cpp", ".c", ".h", ".css", ".html", ".vue", ".php", ".lua",
}
SKIP = {
    "build", "builds", "bin", "obj", "temp", "tmp", "target", "dist", "out",
    "artifacts", "generated", "vendor", "library", "logs", "coverage", "packages",
    "node_modules", "venv", "env", "__pycache__", "usersettings", "cache",
}
PRIVATE = re.compile(r"credential|api[-_]?key|token|auth|secret|private|password|keystore|"
                     r"manifest|signing|profile|config|settings|(^|[-_.])env([-_.]|$)|(^|[-_.])keys?([-_.]|$)")
GENERATED = (".min.js", ".g.cs", ".generated.cs", ".designer.cs", ".bundle.js")


def excluded(name):
    return name.startswith(".") or name in SKIP or PRIVATE.search(name)


def snapshot(root):
    pending = [root]
    files = {}
    count = 0
    while pending:
        folder = pending.pop()
        # Recheck each candidate in case a directory has been replaced meanwhile.
        if not stat.S_ISDIR(folder.lstat().st_mode) or folder.resolve(strict=True) != folder:
            raise OSError()
        with os.scandir(folder) as rows:
            for row in rows:
                count += 1
                if count > MAX_ENTRIES:
                    raise OSError()
                name = row.name.lower()
                if excluded(name):
                    continue
                info = row.stat(follow_symlinks=False)
                if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    continue
                if stat.S_ISDIR(info.st_mode):
                    pending.append(Path(row.path))
                elif (stat.S_ISREG(info.st_mode) and Path(name).suffix in SOURCE
                      and not name.endswith(GENERATED)):
                    files[row.path] = (info.st_size, info.st_mtime_ns, info.st_ino)
    return files


def emit(event, **stats):
    print(json.dumps({"event": event, **stats}), flush=True)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # Argparse normally echoes unrecognized arguments, including local paths.
        raise ValueError()


def main(argv=None, *, sleep=time.sleep):
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("root", nargs="?", default=".", help="Project folder")
    parser.add_argument("--interval", type=int, default=30, help="5 to 3600 seconds")
    parser.add_argument("--duration", type=int, default=28800, help="1 to 86400 seconds")
    parser.add_argument("--once", action="store_true", help="Print the baseline count and exit")
    try:
        args = parser.parse_args(argv)
    except ValueError:
        emit("error", reason="invalid_arguments")
        return 2
    if not 5 <= args.interval <= 3600 or not 1 <= args.duration <= 86400:
        emit("error", reason="invalid_limits")
        return 2
    try:
        path = Path(args.root)
        root = path.resolve(strict=True)
        if (path.is_symlink() or root == root.parent or root == Path.home().resolve()
                or excluded(root.name.lower())):
            raise OSError()
        before = snapshot(root)
        emit("baseline", files=len(before))
        if args.once:
            return 0
        remaining = args.duration
        while remaining:
            seconds = min(args.interval, remaining)
            sleep(seconds)
            remaining -= seconds
            after = snapshot(root)
            if after != before:
                emit("changes", added=len(after.keys() - before.keys()),
                     removed=len(before.keys() - after.keys()),
                     modified=sum(after[k] != before[k] for k in after.keys() & before.keys()),
                     next="review_local_evidence")
            before = after
    except (OSError, RuntimeError):
        emit("error", reason="cannot_scan_project")
        return 1
    except KeyboardInterrupt:
        pass
    emit("stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
