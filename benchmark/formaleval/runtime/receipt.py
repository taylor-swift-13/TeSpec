"""Record the active native build. Run from the private build directory."""

import hashlib
import json
import os
import platform
import shutil
import subprocess
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def executable(name):
    path = Path(shutil.which(name)).resolve()
    return {
        "path": str(path),
        "sha256": digest(path),
        "version": run(name, "--version"),
    }


def source(name):
    commit = run("git", "-C", name, "rev-parse", "HEAD")
    if run("git", "-C", name, "status", "--porcelain", "--untracked-files=no"):
        raise ValueError(f"changed source in {name}")
    return {
        "commit": commit,
        "tracked_changes": "",
        "url": f"https://github.com/rems-project/{name}/tree/{commit}",
    }


def runtime(package):
    directory = Path(os.environ["OPAM_SWITCH_PREFIX"]) / "lib" / package / "runtime"
    return {
        p.relative_to(directory).as_posix(): digest(p)
        for p in sorted(directory.rglob("*"))
        if p.is_file()
    }


def main():
    data = {
        "platform": platform.platform(),
        "sources": {n: source(n) for n in ("cn", "cerberus")},
        "tools": {n: executable(n) for n in ("cn", "clang", "z3")},
        "runtimes": {n: runtime(n) for n in ("cn", "cerberus-lib")},
        "packages": run(
            "opam", "list", "--installed", "--short", "--columns=package"
        ).splitlines(),
    }
    Path("receipt.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
