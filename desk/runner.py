"""Fresh subprocesses and portable evidence. No shell or user-provided paths in children."""
from base64 import b64decode, b64encode
from io import BytesIO
from pathlib import Path
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from .catalog import EXERCISES as LANES, MODES, STAGES, validate
from .core import (PYTHON, ROOT, SOURCES, build_id, canonical, decode, node, pretty,
                   process, read, require, runtime, same, sha)
from .pins import pins, verify_sources

FORMAT = "kpb.public-review/1"
BRIDGES = ROOT / "bridges"


def command(lane):
    src = SOURCES / LANES[lane]["repo"]
    if lane in MODES:
        return [*PYTHON, BRIDGES / "decisions.py", src, lane]
    if lane == "ledger":
        return [*PYTHON, BRIDGES / "reconciliation.py", src]
    if lane in ("outcome", "studio"):
        return [node(), BRIDGES / ("capacity.cjs" if lane == "outcome" else "studio.mjs"), src]
    return [*PYTHON, BRIDGES / "python.py", src, lane]


def expected_files(lane, result):
    if lane == "buying":
        return {"case.json", "receipt.json"}
    if lane == "funding":
        return {"sheet.json"}
    if lane in STAGES:
        return set(("plan.json", "intent.json", "context.json", "decision.json",
                    "entry.json", "close.json", "review.json")[:(2,4,5,7)[STAGES.index(lane)]])
    if lane == "outcome":
        return {"state.json"} if result["status"] == "HELD" else {"state.json", "handoff.docx"}
    if lane == "ledger":
        common = {"inputs.json", "ledger.json", "calculation.json"}
        return common | ({"review.zip", "pin.txt", "replay.json", "withdrawal.pdf"}
                         if result["receipt"] else set())
    if lane == "receipt":
        return {"index.json", "proposal.json",
                "refusal.txt" if result["status"] == "HOLD" else "proposed-index.json"}
    return {
        "buyer": {"buyer-check.json"},
        "applicant": {"worksheet.json"},
        "sme": {"order-ledger.json"},
        "trading": {"synthetic-replay.json", "plan.json", "context.json", "close.json"},
        "studio": {"comparison.json", "comparison.html"},
    }[lane]


def inspect_word(data, state, inputs):
    job = state["job"]
    require(sha(data) == job["staged"]["files"]["Word"] == job["approvalBinding"]["files"]["Word"],
            "The first Word file differs from staging or approval.")
    with ZipFile(BytesIO(data)) as doc:
        require(doc.testzip() is None, "Broken Word container")
        props = ET.fromstring(doc.read("docProps/custom.xml"))
        identity = {prop.attrib["name"]: prop[0].text for prop in props}
        require(identity["WorkId"] == job["id"] and identity["Revision"] == str(job["rev"])
                and identity["ArtifactHash"] == job["artifact"]["hash"]
                and identity["ApprovalScope"] == "release for download", "Word identity mismatch")
        xml = ET.fromstring(doc.read("word/document.xml"))
        paragraphs = ["".join(t.text or "" for t in p.findall(".//{*}t")) for p in xml.findall(".//{*}p")]
        expected = [job["artifact"]["title"], job["artifact"]["documentLabel"]]
        for section in job["artifact"]["sections"]:
            expected.append(section["title"])
            expected.extend(line for line in section["body"].split("\n") if line.strip())
        same(paragraphs, expected, "Word text differs from the approved work.")
        require(inputs["note"] in paragraphs and
                f"Cobalt · booked · {inputs['corrected']} latches" in paragraphs and
                f"Juniper · confirmed · {inputs['other']} latches" in paragraphs,
                "The correction or retained rows are missing from Word.")
    return {"revision": int(identity["Revision"]), "paragraphs": paragraphs}


def resume_word(folder, inputs, result):
    """First release is always the upstream replay's --resume operation."""
    if result["status"] == "HELD":
        require(inputs["other"] is None, "Unexpected capacity hold")
        return
    source = SOURCES / LANES["outcome"]["repo"]
    process([node(), source / "replay.cjs", "--resume"], cwd=folder)
    state = decode(read(folder / "state.json"))
    return inspect_word(read(folder / "handoff.docx"), state, inputs)


def invoke(lane, inputs):
    validate(lane, inputs)
    with tempfile.TemporaryDirectory(prefix="kpb-run-") as tmp:
        folder = Path(tmp)
        result = decode(process(command(lane), cwd=folder, data=canonical(inputs)).stdout)
        if lane == "outcome":
            result["wordReadback"] = resume_word(folder, inputs, result)
        files = {p.name: read(p) for p in folder.iterdir()}
        require(set(files) == expected_files(lane, result), f"Unexpected {lane} output inventory.")
        require(all(files.values()), "Empty output artifact.")
        if lane == "studio":
            snapshot = decode(files["comparison.json"])
            report = files["comparison.html"].decode()
            require(snapshot["sha256"] == result["sha256"] and result["sha256"] in report
                    and result["id"] in report and result["verdict"] in report
                    and f"Revision {result['revision']}" in report, "Studio export mismatch")
            same(snapshot["payload"]["result"], result["result"], "Studio JSON result mismatch")
        return result, files


def envelope(lane, inputs, result, files, environment):
    body = {"format": FORMAT, "lane": lane, "inputs": inputs, "result": result,
            "source": pins()[LANES[lane]["repo"]], "runtime": environment, "harness": build_id(),
            "artifacts": {name: {"sha256": sha(data), "base64": b64encode(data).decode()}
                          for name, data in files.items()}}
    return {**body, "revision": sha(canonical(body))}


def run(lane, inputs):
    validate(lane, inputs)
    environment = runtime()
    verify_sources()
    result, files = invoke(lane, inputs)
    return envelope(lane, inputs, result, files, environment)


def unpack(packet):
    require(type(packet) is dict and set(packet) == {
        "format", "lane", "inputs", "source", "result", "runtime", "harness", "artifacts", "revision"
    }, "Wrong review record shape.")
    lane = packet["lane"]
    validate(lane, packet["inputs"])
    require(packet["format"] == FORMAT and type(packet["result"]) is dict
            and type(packet["artifacts"]) is dict, "Wrong review record format.")
    require(sha(canonical({k: v for k, v in packet.items() if k != "revision"})) == packet["revision"],
            "Record changed. Choose the original saved run.")
    require(set(packet["artifacts"]) == expected_files(lane, packet["result"]),
            "Missing or unexpected result file.")
    files = {}
    for name, obj in packet["artifacts"].items():
        require(type(obj) is dict and set(obj) == {"base64", "sha256"}
                and type(obj["base64"]) is str, "Invalid file metadata.")
        data = b64decode(obj["base64"], validate=True)
        require(data and sha(data) == obj["sha256"], f"Damaged {name}")
        files[name] = data
    return files


def reopen(raw):
    packet = decode(raw)
    files = unpack(packet)
    require(raw == pretty(packet), "Record bytes changed. Use the unedited download.")
    lane, inputs, result = packet["lane"], packet["inputs"], packet["result"]
    environment = runtime()
    same(envelope(lane, inputs, result, files, environment), packet,
         "Runtime, source version or harness changed. Open this file in its original edition with the same runtime.")
    verify_sources()
    actual, rerun = invoke(lane, inputs)
    same(actual, result, "Saved verdict differs from fresh source execution.")
    if lane != "outcome":
        require(files == rerun, "Artifacts differ from the fresh execution.")
    else:
        # Work IDs and clocks vary. Check the supplied job in its own process, then
        # compare its exact released bytes, not those of a new unrelated job.
        with tempfile.TemporaryDirectory(prefix="kpb-open-") as tmp:
            folder = Path(tmp)
            (folder / "state.json").write_bytes(files["state.json"])
            shape = process([*command(lane), "inspect"], cwd=folder, data=canonical(inputs))
            same(decode(shape.stdout), result["after"], "Restored work has different facts.")
            same(resume_word(folder, inputs, result), result["wordReadback"],
                 "Reopened Word text differs from the saved revision.")
            require(files == {p.name: read(p) for p in folder.iterdir()},
                    "Reopened Word bytes differ from the saved revision.")
    return packet


def save(packet, dest):
    files = unpack(packet)
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name, data in {**files, "run.kpb.json": pretty(packet)}.items():
        with (dest / name).open("xb") as target:
            target.write(data)


def verify_folder(folder):
    require(folder.is_dir() and not folder.is_symlink(), "Expected a run directory.")
    packet = reopen(read(folder / "run.kpb.json"))
    files = unpack(packet)
    require(set(p.name for p in folder.iterdir()) == set(files) | {"run.kpb.json"},
            "Unexpected run directory contents.")
    for name, data in files.items():
        require(read(folder / name) == data, f"Saved file does not match revision: {name}")
    return packet
