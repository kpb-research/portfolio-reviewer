"""Local maintenance only. Create a reproducible, source-free distribution from Git."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from desk.core import build_id, inventory_bytes, pretty, read, require, runtime_files, sha
from desk.pins import pins


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def freeze():
    files = runtime_files()
    (ROOT / "RUNTIME.sha256").write_bytes(inventory_bytes(files))
    print("Review the changed runtime before committing.", build_id())


def package(dest):
    require(not git("status", "--porcelain", "--untracked-files=all"), "Package a clean checkout.")
    prefix = git("rev-parse", "--show-prefix").decode().strip()
    require(prefix == "", "Run inside the independent portfolio-reviewer checkout")
    files = runtime_files()
    extras = {".gitignore", "README.md", "tests/test_harness.py", "tests/browser.py",
              "RUNTIME.sha256", "tools/release.py"}
    # The case supplement ships alongside the unchanged desk. An unlisted file
    # still fails the exact tracked inventory below.
    supplement = {"decisions/" + name for name in (
        "README.md", "cases.css", "cases.js", "checks.py", "engine.py",
        "examples.json", "index.html", "process.py", "serve.py",
        "test_decisions.py", "test_interface.py", "worksheets.py")}
    require(read(ROOT / "DECISIONS.sha256") ==
            inventory_bytes({name: sha(read(ROOT / name)) for name in supplement}),
            "Decision case inventory differs from its release.")
    allowed = set(files) | extras | supplement | {"RELEASE.json", "DECISIONS.sha256"}
    paths = {p.decode() for p in git("ls-files", "-z", "--", ".").split(b"\0") if p}
    # CI is tracked and required in the checkout, never shipped in the runnable ZIP.
    tracked = allowed | {".github/workflows/reproducibility.yml"}
    require(paths == tracked, f"Unreviewed package inventory: {paths ^ tracked}")
    commit = git("rev-parse", "HEAD").decode().strip()
    tree = git("rev-parse", "HEAD^{tree}").decode().strip()
    base = pins()["portfolio-reviewer"]
    git("merge-base", "--is-ancestor", base["commit"], commit)
    for frozen in ("RELEASE.json", "contracts/main.txt", "contracts/evidence.json",
                   "contracts/independent.json", "contracts/MAPPING.md", "contracts/ACCEPTANCE.md"):
        require(not git("diff", "--name-only", base["commit"], commit, "--", frozen),
                "Published baseline changed: " + frozen)
    baseline = "937de4ac60a4898bc176705b27aff9bbfd7f305b"
    git("merge-base", "--is-ancestor", baseline, commit)
    frozen_contracts = git("ls-tree", "-r", "--name-only", baseline, "contracts").decode().splitlines()
    require(not git("diff", "--name-only", baseline, commit, "--", *frozen_contracts),
            "Earlier published contracts changed")
    identity = {"format":"kpb.portfolio-release/3", "integrationBase": {
        "commit":baseline, "tree":git("rev-parse", baseline+"^{tree}").decode().strip()}, "commit":commit, "tree":tree, "base":base,
                "harnessSha256":build_id(), "publicSourcesIncluded":False}
    stamp = datetime.fromtimestamp(int(git("show", "-s", "--format=%ct", "HEAD")), timezone.utc)
    contents = {name:git("show", commit + ":" + prefix + name) for name in sorted(allowed)}
    for name, raw in contents.items():
        require(raw == read(ROOT / name), f"Working file differs from Git: {name}")
    contents["BASE_RELEASE.json"] = contents.pop("RELEASE.json")
    identity["pins"] = pins()
    identity["files"] = {name:sha(raw) for name, raw in contents.items()}
    contents["RELEASE.json"] = pretty(identity)
    folder = "KPB-Reviewer-Leap/"
    with ZipFile(dest, "x", compression=ZIP_DEFLATED) as out:
        for name, raw in sorted(contents.items()):
            info = ZipInfo(folder + name, stamp.timetuple()[:6])
            info.create_system = 3
            info.external_attr = (0o100755 if name == "review.py" else 0o100644) << 16
            out.writestr(info, raw, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(dest) as check:
        require(check.testzip() is None and len(check.namelist()) == len(contents),
                "Distribution readback failed")
        for name, raw in contents.items():
            require(check.read(folder + name) == raw, f"Packaged bytes differ: {name}")
    print(commit, tree)
    print(sha(dest.read_bytes()), dest.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--freeze", action="store_true", help="update checksums after a reviewed code change")
    group.add_argument("--zip", type=Path, help="build from a clean, committed candidate")
    options = parser.parse_args()
    if options.freeze:
        freeze()
    else:
        package(options.zip)
