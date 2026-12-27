#!/usr/bin/env python3
"""KPB public reviewer. All commands except initial setup work offline."""
import argparse
import json
from pathlib import Path
import sys
from zipfile import BadZipFile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from desk.catalog import EXERCISES as LANES, STAGES, defaults
from desk.core import ROOT, build_id, decode, pretty, read, runtime
from desk.pins import setup, verify_sources
from desk.runner import reopen, run, save, verify_folder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    install = commands.add_parser("setup", help="get the ten pinned public trees once")
    install.add_argument("--from", type=Path, dest="local", metavar="DIR",
                         help="instead read Git objects offline from DIR/<repo>")
    commands.add_parser("doctor", help="check runtimes, pins and published manifests")
    commands.add_parser("list", help="show lane names and authentic entry points")
    example = commands.add_parser("example", help="print editable JSON for one lane")
    example.add_argument("lane", choices=LANES)
    example.add_argument("--after", type=Path, help="verified preceding timeline .kpb.json")
    start = commands.add_parser("serve", help="start the local reviewer index")
    start.add_argument("--port", type=int, default=8731, help="127.0.0.1 port, 0 for automatic")
    demo = commands.add_parser("run", help="execute an exercise in a fresh process")
    demo.add_argument("lane", choices=LANES)
    demo.add_argument("--input", type=Path, help="complete JSON object from example")
    demo.add_argument("--out", type=Path, help="new directory for the run and raw files")
    check = commands.add_parser("verify", help="re-execute a .kpb.json, run folder or evidence set")
    check.add_argument("path", type=Path)
    smoke = commands.add_parser("smoke", help="execute the evidence contract and regressions")
    smoke.add_argument("--out", type=Path, help="new evidence directory")
    args = parser.parse_args()
    build_id()
    if args.command == "list":
        for key, lane in LANES.items():
            print(f"{key:10} {lane['title']:22} {lane['repo']}/{lane['entry']}")
        return
    if args.command == "example":
        draft = defaults(args.lane)
        if args.lane in STAGES[1:]:
            if not args.after:
                parser.error("Use --after with the saved preceding run.")
            prior = reopen(read(args.after))
            if prior["lane"] != STAGES[STAGES.index(args.lane)-1]:
                parser.error("Use the immediately preceding stage.")
            draft["trail"] = prior["result"]["continuation"]
        elif args.after:
            parser.error("This exercise does not take a previous stage.")
        sys.stdout.buffer.write(pretty(draft))
        return
    if args.command in ("doctor", "setup"):
        print("Runtime", runtime())
        print("Harness SHA-256", build_id())
        sources = setup(args.local) if args.command == "setup" else verify_sources()
        for name, row in sources.items():
            print(f"OK  {name}  {row['commit']}  tree {row['tree']}  ({row['files']} files)")
        print("Verified all public source trees. Start with python3 review.py serve")
    elif args.command == "serve":
        from desk.server import serve
        serve(args.port)
    elif args.command == "run":
        inputs = decode(read(args.input, 16384)) if args.input else defaults(args.lane)
        record = run(args.lane, inputs)
        output = args.out or ROOT / ".work" / record["revision"][:16]
        if not args.out and output.exists():
            # Still recompute. Never display a result from the existing directory.
            import uuid
            output = output.with_name(output.name + "-" + uuid.uuid4().hex[:8])
        save(record, output)
        print(json.dumps(record["result"], ensure_ascii=False, indent=2))
        print("Run", record["revision"], "\nSaved", output.resolve())
    elif args.command == "smoke":
        from desk.evidence import smoke
        smoke(args.out)
    else:
        p = args.path
        if p.is_dir() and (p / "manifest.json").exists():
            from desk.evidence import verify
            verify(p)
            return
        packet = verify_folder(p) if p.is_dir() else reopen(read(p))
        print("VERIFIED", packet["lane"], packet["revision"])


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, OSError, KeyError, IndexError, BadZipFile, RecursionError) as exc:
        sys.exit(f"REFUSED  {exc}")
    except KeyboardInterrupt:
        sys.exit(130)
