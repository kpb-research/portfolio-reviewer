"""Execute a fixed evidence plan and reconstruct its verdict from recorded work."""
from pathlib import Path
import re
import sys
import tempfile
import uuid

from .catalog import LANES, defaults
from .core import (CONTRACTS, PYTHON, ROOT, SOURCES, build_id, canonical, decode, node, pretty,
                   process, read, require, runtime, same, sha)
from .pins import verify_sources
from .runner import BRIDGES, run, save, unpack, verify_folder

PLAN_DIGEST = "4d89afab604a2a2ecffc067d8776da61c50670c57a657100519c720390324861"


LEAP_DIGEST = "370d41b3862ab3fec7128cb28fb12942499160d6b6a25bd67ce17da61a6769e9"


DECISION_DIGEST = "a6265bb2c1be437d3fa4b5fc2c69f7b42965b7adb3b133325fdcf1aaae2db676"


def plan():
    data = read(CONTRACTS / "evidence.json")
    require(sha(data) == PLAN_DIGEST, "Smoke plan changed.")
    supplement = read(CONTRACTS / "leap.json")
    require(sha(supplement) == LEAP_DIGEST, "Integration smoke plan changed.")
    contract, delta = decode(data), decode(supplement)
    for key in ("cases", "preserve"):
        contract[key].extend(delta[key])
    extension = read(CONTRACTS / "decisions.json")
    require(sha(extension) == DECISION_DIGEST, "Decision plan changed.")
    additions = decode(extension)
    for key in ("cases", "preserve"):
        contract[key].extend(additions[key])
    ids = [case["id"] for case in contract["cases"]]
    require(len(ids) == len(set(ids)) == 75, "Incomplete or duplicate case set")
    contract["format"] = "kpb.smoke/3"
    return contract


def source(lane):
    return SOURCES / LANES[lane]["repo"]


def regressions():
    """Use upstream runners unmodified. Require their successful exit and test counts."""
    results = {}
    suites = {
        "buyer": (31, [], ["-m", "unittest", "discover", "-s", "tests", "-v"]),
        "applicant": (46, [], ["-m", "unittest", "discover", "-s", "tests", "-v"]),
        "sme": (12, [], ["-m", "unittest", "discover", "-s", "tests", "-v"]),
        "receipt": (8, ["continuation"], ["-m", "unittest", "-v", "test_update", "test_cli"]),
        "trading": (14, [], ["-I", "test_review.py"]),
    }
    for lane, (count, path, args) in suites.items():
        cmd = [sys.executable, "-S", "-B", *args]
        p = process(cmd, cwd=source(lane).joinpath(*path), timeout=90)
        log = p.stderr.decode()
        require(re.search(rf"^Ran {count} tests in .+\s+OK\s*$", log, re.M),
                f"Unexpected {lane} regression summary")
        results[lane] = {"tests": count, "command": "python3 " + " ".join(cmd[1:]),
                         "cwd": "/".join(path) or "."}
    timeline = process([*PYTHON, "test_timeline.py"], cwd=source("trading"), timeout=90)
    require(re.search(r"^Ran 10 tests in .+\s+OK\s*$", timeline.stderr.decode(), re.M),
            "Unexpected timeline regression summary")
    results["timeline"] = {"tests": 10, "command": "python3 -ISB test_timeline.py"}
    for script, count in (("test_verify.py", 10), ("test_reviewer.py", 12)):
        result = process([*PYTHON, script], cwd=source("ledger"), timeout=90)
        require(re.search(rf"^Ran {count} tests in .+\s+OK\s*$", result.stderr.decode(), re.M),
                "Unexpected ledger test summary")
        results["ledger/" + script] = {"command": "python3 -ISB " + script, "tests": count}
    checks = decode(process([*PYTHON, "reviewer.py", "controls"], cwd=source("ledger")).stdout)
    same([c["outcome"] for c in checks], [
        "INVALID_ARCHIVE", "PACKAGE_HASH", "MISSING_SOURCE", "SOURCE_MISMATCH", "RESOURCE_MISMATCH",
        "EVIDENCE_MISMATCH", "UNSUPPORTED_SCOPE", "SELECTION_MISMATCH", "LEDGER_MISMATCH", "UNKNOWN (null)"
    ], "Ledger refusals changed")
    require(all(c["exit"] == 2 and c["stdout_bytes"] == 0 for c in checks[:-1])
            and checks[-1]["exit"] == 0, "Ledger refusal produced a result")
    results["ledgerControls"] = {"command": "python3 -ISB reviewer.py controls", "checks": checks}
    p = process([node(), "--test", "--test-reporter=tap", "test_studio.mjs"], cwd=source("studio"))
    for name, value in {"tests": 7, "pass": 7, "fail": 0, "cancelled": 0, "skipped": 0, "todo": 0}.items():
        require(f"# {name} {value}" in p.stdout.decode().splitlines(), f"Studio {name} changed")
    results["studio"] = {"tests": 7, "command": "node --test --test-reporter=tap test_studio.mjs"}
    appendix = process([*PYTHON, "field-lab/check_exhibit.py"], cwd=source("receipt"))
    require(appendix.stdout.startswith(b"PASS: 6 sections; 9 local references;"), "Field Lab failed")
    results["fieldLab"] = {"command": "python3 -ISB field-lab/check_exhibit.py",
                           "result": appendix.stdout.decode().strip()}
    with tempfile.TemporaryDirectory(prefix="kpb-published-") as tmp:
        p = process([node(), source("outcome") / "replay.cjs"], cwd=tmp)
        dirs = list(Path(tmp).glob("capacity-*"))
        require(len(dirs) == 1 and p.stdout.count(b"  Blocked ") == 12,
                "Expected one Outcome replay and 12 refusals")
        job = decode(read(dirs[0] / "state.json"))["job"]
        data = read(dirs[0] / "handoff.docx")
        require(sha(data) == job["approvalBinding"]["files"]["Word"] == job["staged"]["files"]["Word"],
                "Published replay Word digest mismatch")
        from io import BytesIO
        from zipfile import ZipFile
        with ZipFile(BytesIO(data)) as document:
            xml = document.read("word/document.xml")
            require(b"133/140 prints" in xml and b"Keep the proof sheet with the drying rack." in xml,
                    "Published replay Word content mismatch")
        results["outcome"] = {"command": "node replay.cjs", "refusals": 12,
                              "firstWord": "staging and approval match, text checked"}
    return results


def supplemental(cash):
    rows = {}
    with tempfile.TemporaryDirectory(prefix="kpb-controls-") as tmp:
        for lane in ("sme", "trading", "applicant"):
            data = canonical(cash) if lane == "applicant" else b""
            p = process([*PYTHON, BRIDGES / "controls.py", source(lane), lane], cwd=tmp, data=data)
            rows[lane] = decode(p.stdout)
    return rows


def field(obj, path):
    for part in path.split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def inputs_for(case, packets):
    draft = defaults(case["lane"]) | case.get("set", {})
    if "after" in case:
        previous = packets[case["after"]]["result"]
        same(previous["next"], case["lane"], "Out-of-order plan")
        draft["trail"] = previous["continuation"]
    return draft


def assess(contract, packets):
    observations = {}
    for case in contract["cases"]:
        name, lane = case["id"], case["lane"]
        record = packets[name]
        require(record["lane"] == lane, f"Wrong exercise in {name}")
        same(record["inputs"], inputs_for(case, packets), f"Wrong inputs in {name}")
        checked = {}
        for key, value in case["expect"].items():
            actual = field(record["result"], key)
            same(actual, value, f"{name}: unexpected {key} = {actual!r}, expected {value!r}")
            checked[key] = actual
        observations[name] = {
            "lane": lane, "revision": record["revision"], "observed": checked,
            "files": {k: v["sha256"] for k, v in record["artifacts"].items()},
        }
    for left, right, paths in contract["preserve"]:
        for path in paths:
            same(field(packets[left]["result"], path), field(packets[right]["result"], path),
                 f"{left} to {right}: unexpected change in {path}")
    return observations


def reconstruct(folder, contract):
    # Reopen in reverse order so no initial run relies on being the latest.
    packets = {case["id"]: verify_folder(folder / case["id"]) for case in reversed(contract["cases"])}
    observations = assess(contract, packets)
    worksheet = decode(unpack(packets["cash"])["worksheet.json"])
    controls = supplemental(worksheet["record"])
    print("Running published regressions and the original restart exercise…", flush=True)
    upstream = regressions()
    return {"format": contract["format"], "verdict": "PASS_SCOPED",
            "scope": "Public source exercises and harness replay on synthetic inputs only",
            "runtime": runtime(), "harness": build_id(), "contract": PLAN_DIGEST, "integrationContract": LEAP_DIGEST,
            "decisionContract": DECISION_DIGEST,
            "sources": verify_sources(), "publishedRegressions": upstream,
            "additionalSourceControls": controls, "cases": observations, "preserved": contract["preserve"]}


def summary(manifest):
    print(f"PASS_SCOPED  {len(manifest['sources'])} trees, {len(manifest['cases'])} reopened runs, "
          f"{sum(len(r['observed']) for r in manifest['cases'].values())} observed expectations, "
          f"{sum(len(row[2]) for row in manifest['preserved'])} preserved values, "
          f"{sum(row.get('tests', 0) for row in manifest['publishedRegressions'].values())} upstream tests.")


def smoke(dest=None):
    contract = plan()
    runtime()
    verify_sources()
    folder = dest or ROOT / ".work" / ("smoke-" + uuid.uuid4().hex[:10])
    folder.mkdir(parents=True, mode=0o700, exist_ok=False)
    print("Evidence", folder.resolve(), flush=True)
    packets = {}
    for case in contract["cases"]:
        packet = run(case["lane"], inputs_for(case, packets))
        packets[case["id"]] = packet
        save(packet, folder / case["id"])
    print("Reopening saved records and comparing file contents…", flush=True)
    actual = reconstruct(folder, contract)
    with (folder / "manifest.json").open("xb") as f:
        f.write(pretty(actual))
    require(read(folder / "manifest.json") == pretty(actual), "Manifest readback failed")
    summary(actual)


def verify(folder):
    contract = plan()
    require(folder.is_dir() and not folder.is_symlink(), "Expected an evidence directory.")
    require({p.name for p in folder.iterdir()} == {"manifest.json", *(c["id"] for c in contract["cases"])},
            "Evidence inventory changed.")
    raw = read(folder / "manifest.json")
    recorded = decode(raw)
    require(recorded["verdict"] == "PASS_SCOPED", "Wrong verdict.")
    same(recorded["contract"], PLAN_DIGEST, "Base contract changed.")
    same(recorded["integrationContract"], LEAP_DIGEST, "Integration contract changed.")
    same(recorded["decisionContract"], DECISION_DIGEST, "Decision plan changed.")
    same(recorded["runtime"], runtime(), "Runtime changed.")
    same(recorded["sources"], verify_sources(), "Source evidence changed.")
    same(recorded["harness"], build_id(), "Harness changed.")
    actual = reconstruct(folder, contract)
    require(raw == pretty(actual), "Manifest differs from freshly verified evidence.")
    summary(actual)
