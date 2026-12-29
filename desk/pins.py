"""Materialize only exact public Git objects. Verify all bytes again without Git."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import tempfile

from .core import (CONTRACTS, ROOT, SOURCES, canonical, decode, process, read,
                   require, sha)

LOCK_SHA256 = "c3b0c518d3e6e564054bd6fd779e50ead1f739da37d8a5e211508a919011862b"
OWNER = "kpb-research"


def historical_pins():
    raw = read(CONTRACTS / "main.txt")
    require(sha(raw) == LOCK_SHA256, "The eight-repository pin set changed.")
    result = {}
    for line in raw.decode().splitlines():
        repo, commit, tree = line.split()
        result[repo] = {"repository": f"{OWNER}/{repo}", "commit": commit, "tree": tree}
    require(len(result) == 8, "Incomplete source set.")
    return result


def pins():
    # Historical main.txt remains byte-identical, including the earlier Outcome job.
    original = historical_pins()
    raw = read(CONTRACTS / "integration.txt")
    require(sha(raw) == "acf6a0de09b35f7c3d13533b7433637d73a37ddf3ab929c13f35d2c75ae9ebda",
            "Integration pins changed.")
    updates = read(CONTRACTS / "decisions.txt")
    require(sha(updates) == "df3e070628f6f07ec47b78d7c29b60ac04ee5af1130eaff9d11e78c92cb43f44",
            "Decision source pins changed.")
    for line in (raw.decode().splitlines() + updates.decode().splitlines()):
        repo, commit, tree = line.split()
        original[repo] = {"repository": f"{OWNER}/{repo}", "commit": commit, "tree": tree}
    require(len(original) == 10, "Incomplete release source set.")
    return original


def git_id(kind, content):
    # Git object IDs identify published objects. No authorship or trust is implied.
    header = f"{kind} {len(content)}\0".encode()
    return hashlib.sha1(header + content).hexdigest()


def inventory(folder):
    """Rebuild Git's canonical tree from the actual files, including untracked bytes."""
    records = {}

    def tree(path):
        require(path.is_dir() and not path.is_symlink(), "Missing or linked source directory")
        entries = []
        for p in path.iterdir():
            require(not p.is_symlink(), "A source path was replaced with a link.")
            key = p.relative_to(folder).as_posix()
            name = p.name.encode()
            if p.is_dir():
                kind, oid, sort_key = b"40000", tree(p), name + b"/"
            else:
                raw = read(p)
                require(os.name == "nt" or not p.stat().st_mode & 0o111,
                        f"Unexpected executable bit: {key}")
                kind, oid, sort_key = b"100644", git_id("blob", raw), name
                records[key] = sha(raw)
            entries.append((sort_key, kind + b" " + name + b"\0" + bytes.fromhex(oid)))
        return git_id("tree", b"".join(row for _, row in sorted(entries)))

    return tree(folder), records


def manifests(repo, folder, files):
    """Only claims about bytes present here. Private lineage is not verified."""
    checksums = 0
    ranges = 0
    blobs = 0
    for name in ("SHA256SUMS", "EVIDENCE_BOUNDARIES.sha256", "examples/SHA256SUMS"):
        if name not in files:
            continue
        for line in read(folder / name).decode().splitlines():
            digest, path = line.split(maxsplit=1)
            path = path.removeprefix("./")
            require(files.get(path) == digest, f"{repo} failed {name} at {path}")
            checksums += 1
    if repo == "ledger-reconciliation-reviewer":
        name = "SOURCE_MANIFEST.json"
        claimed = decode(read(folder / name))["files"]
        require(set(claimed) == set(files) - {name}, "Incomplete ledger source inventory")
        for path, item in claimed.items():
            require(files[path] == item["sha256"] and (folder/path).stat().st_size == item["bytes"],
                    f"Ledger source mismatch at {path}")
            checksums += 1
    if repo == "portfolio-reviewer":
        name = "RELEASE.json"
        published = decode(read(folder / name))
        require(published["files"] == {p:h for p,h in files.items() if p != name}
                and published["commit"] == "40a7b0bdd361ef0ebd127117cb92a4507c191e51"
                and read(folder/"contracts/main.txt") == read(CONTRACTS/"main.txt"),
                "Historical portfolio receipt mismatch")
        checksums += len(published["files"])
    if "SOURCES.json" in files:
        info = decode(read(folder / "SOURCES.json"))
        if "lines_1_based_inclusive" in info:
            lines = read(folder / "kernel.js").splitlines(True)
            for item in info["lines_1_based_inclusive"]:
                lo, hi = item["kernel"]
                require(sha(b"".join(lines[lo-1:hi])) == item["sha256"],
                        "Outcome kernel source range changed")
                ranges += 1
        for item in info.get("source_files", []):
            require(files[item["file"]] == item["sha256"], "Published source hash mismatch")
            raw = read(folder / item["file"])
            if item["mode"] == "exact_file" and "origin_blob" in item:
                require(git_id("blob", raw) == item["origin_blob"], "Source blob mismatch")
                blobs += 1
            lines = raw.splitlines(True)
            for span in item.get("ranges", []):
                count = span["end"] - span["start"] + 1
                matches = [i for i in range(len(lines) - count + 1)
                           if sha(b"".join(lines[i:i+count])) == span["sha256"]]
                require(len(matches) == 1, f"Unverified source range {span['name']}")
                ranges += 1
    if "SOURCE.md" in files:
        for path, oid in re.findall(r"^\| ([\w./-]+) \| ([0-9a-f]{40}) \|$",
                                    read(folder / "SOURCE.md").decode(), re.M):
            require(path in files and git_id("blob", read(folder / path)) == oid,
                    f"Source blob mismatch at {path}")
            blobs += 1
    return {"checksumRows": checksums, "rangeHashes": ranges, "blobIds": blobs}


# Full setup verifies the public commit objects. The offline kit binds those
# ten checks to the exact byte inventories without redistributing email headers.
KIT_PROOF = "2f5f4741c1477f5360df12df7149608d03016d00dcf6a1950ef553141e94e7be"


def verify_tree(base, repo, pin):
    folder = base / repo
    tree, files = inventory(folder)
    require(tree == pin["tree"], f"Source tree differs for {repo}. Use an intact setup.")
    return {**pin, "files": len(files), "inventorySha256": sha(canonical(files)),
            **manifests(repo, folder, files)}


def verify_sources(base=SOURCES):
    expected = pins()
    require(base.is_dir() and not base.is_symlink(), "Sources unavailable. Run python3 review.py setup.")
    names = {p.name for p in base.iterdir()}
    if names == set(expected) | {"verified-trees.json"}:
        raw = read(base / "verified-trees.json")
        require(sha(raw) == KIT_PROOF, "Offline pin receipt changed.")
        actual = {name: verify_tree(base, name, pin) for name, pin in expected.items()}
        require(canonical(actual) == raw, "Offline inventory changed.")
        return actual
    objects = base / "objects"
    require(objects.is_dir() and not objects.is_symlink(), "Missing source identities")
    require(names == set(expected) | {"objects"}
            and {p.name for p in objects.iterdir()} == set(expected), "Unexpected source set")
    for repo, pin in expected.items():
        obj = read(objects / repo)
        require(git_id("commit", obj) == pin["commit"], f"Commit differs for {repo}")
        require(obj.startswith(f"tree {pin['tree']}\n".encode()), f"Wrong tree binding for {repo}")
    return {name: verify_tree(base, name, pin) for name, pin in expected.items()}


def setup(local=None):
    """Atomic setup. Never replace an existing checkout, including a damaged one."""
    if SOURCES.exists() or SOURCES.is_symlink():
        return verify_sources()
    git = shutil.which("git")
    require(git, "Git is needed for setup only.")
    env = os.environ.copy()
    env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull})
    with tempfile.TemporaryDirectory(dir=ROOT, prefix="setup-") as scratch:
        temp = Path(scratch)
        out = temp / "sources"
        (out / "objects").mkdir(parents=True)
        for repo, pin in pins().items():
            print(f"Reading {pin['repository']} @ {pin['commit'][:12]}", flush=True)
            if local:
                root = Path(local).resolve() / repo
                require(root.is_dir(), f"Missing local clone {repo}")
            else:
                root = temp / repo
                process([git, "init", "-q", "--bare", str(root)], env=env)
                url = f"https://github.com/{pin['repository']}.git"
                process([git, "-c", "credential.helper=", "fetch", "-q", "--no-tags",
                         "--depth=1", url, pin["commit"]], cwd=root, env=env, timeout=90)

            def git_read(*args):
                return process([git, "--no-replace-objects", *args], cwd=root, env=env).stdout

            commit = git_read("cat-file", "commit", pin["commit"])
            require(git_id("commit", commit) == pin["commit"], f"Wrong object for {repo}")
            (out / "objects" / repo).write_bytes(commit)
            for entry in git_read("ls-tree", "-rz", pin["commit"]).split(b"\0"):
                if not entry:
                    continue
                meta, name = entry.split(b"\t", 1)
                mode, kind, oid = meta.decode().split()
                parts = name.decode().split("/")
                require(mode == "100644" and kind == "blob" and
                        all(re.fullmatch(r"[a-zA-Z0-9_.-]+", s) and s not in (".", "..", ".git")
                            for s in parts), "Unsupported source path or type")
                path = out.joinpath(repo, *parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as target:
                    target.write(git_read("cat-file", "blob", oid))
        proof = verify_sources(out)
        require(not SOURCES.exists(), "Another setup completed.")
        out.rename(SOURCES)
        return proof
