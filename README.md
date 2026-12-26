# KPB portfolio reviewer

Change one fictional input, run a public implementation and inspect the file it produced. Start with **Outcome OS A**. A contributor corrects one count, which retires the old approval. The first Word download comes from a second Node process that reopens the approved job.

This is a local reviewer for seven public editions. It does not access private products, models, accounts or financial systems. Use synthetic data only. The seven exercises keep their own economic and workflow rules.

## Run locally

Use **Python 3.12**, **Node.js 24** on PATH as `node`, a modern browser and a writable folder. Initial setup also needs Git. No npm or Python packages are required for the app, smoke test or standard tests.

Extract the entire ZIP. Open a terminal in the folder containing `review.py`. In a source checkout this is `harness/`.

```sh
python3 review.py setup
python3 review.py doctor
python3 review.py serve
```

The default address is [http://127.0.0.1:8731](http://127.0.0.1:8731). Use the printed address. If the port is busy, try `python3 review.py serve --port 0`. Keep the terminal open. Ctrl+C stops the index and original demo servers. Use the same port and browser profile to reopen an original Outcome OS session.

- **First setup** fetches the eight exact public Git commits by HTTPS. No key, login or API is needed. The ZIP contains only this harness. The upstream editions retain their own terms, including restrictions on redistribution.
- **Offline setup** uses `python3 review.py setup --from /path/to/clones` instead. Supply a parent directory with eight Git checkouts named as in [the pin list](contracts/main.txt), each containing its pinned commit. Setup reads Git objects and ignores working-copy changes. It never changes those repositories.
- **After setup** the app and verification run offline. Explicit links marked GitHub leave the local index. The original Python demos run on their own loopback ports. Some original pages use local storage or URL fragments. The index keeps recent inputs in the current tab. Downloads can contain all fictional inputs, notes and reasons.
- On systems with multiple Python versions, replace `python3` with `python3.12`. Use the same Python and Node patch versions when reopening evidence. Do not run Python with optimization. If a source check fails, keep the suspect copy intact and run setup in a fresh extraction. Existing source caches and output directories are never overwritten.

## A short reviewer journey

1. Run **Outcome OS A**. Cobalt changes from 17 to 23. Juniper stays at 39 and delivered Sable is excluded. The total moves from 56 to 62 against 60. Check the old approval and revoked assignment refusals.
2. Choose **Word file**. Open **Inspect run & files** and compare the text extracted from the first DOCX with the retained owner instruction. **Save run** downloads the complete `.kpb.json` with its revision, inputs, source, output and raw files.
3. Set Cobalt's corrected count to 21. Earlier downloads disappear. Run again for an exact fit and save the second result. Leave Juniper blank to withhold a count. Review and approval should be blocked. A stated zero is a distinct, complete fact.
4. Restart the server and use **Open saved run** for either saved file. The harness reruns the source and restores the selected revision. It refuses damaged records. The kernel's one-day permission limit still applies. After expiry inspect already saved files or run a new exercise.
5. Try **SME cash timing**. Move the advance from April 9 to April 16. Cash at cost moves from 2,080 to −1,190 IDR while closing cash stays at 2,080. The starting order is loss-making. Positive closing cash alone never establishes viability.
6. Open the original demo from the link above any form. These sessions start independently with the published examples. Decision Studio can import the **Comparison JSON** from this index. The index's **Save run** file is a different format.

## What runs

| CLI name | Public operation | Boundary |
| --- | --- | --- |
| `outcome` | Kernel commands, simulated two-role correction and original `replay.cjs --resume`. Word ZIP, XML text, identity, staging and approval are checked. | Counts only. Permission to download does not send or promise delivery. No authenticated collaboration. |
| `buyer` | Public RAM exercise plus independent `rd1.order_cost.parse` of a one-unit IDR quote. | Missing charges remain unresolved. The comparison dependency of `assess` is unpublished. No purchase recommendation. |
| `applicant` | Public reviewer and original applicability and loan-math functions on a new household record. | Funding and recurring cash are separate. Stale fee protection is a public adapter guard. No approval, lender or durable application. |
| `sme` | Actual `smecash.order.compute` event ledger. The index uses a full advance and no loan. Smoke also tests a new financed case. | Rights and timing are distinct. Same-day event order is assumed. No legal permission, collateral review or lending decision. |
| `trading` | Original manual evaluator through the published Desk on newly authored stages. The original browser and CLI use the packaged episodes. | Counterfactual, scripted and synthetic. The custom report needs its stages and this harness. No blind study, trades or evidence of skill. |
| `studio` | Published model, snapshot, file and URL reopen, printable HTML. Each run starts at the source baseline with a reproducible scenario ID. | Earlier public sample. Usability is an assumption. No private successor or pricing claim. |
| `receipt` | Original `continuation/update.py` in fresh processes with a fictional index. The linked Field Lab is a static exhibit. | Proposals only. Locator syntax and selected ID relationships are checked. No authentication, dispatch, repository lookup or live update. |

**Quant remains at the exact archive release gate.** No Quant runner or reconstructed private product is included. No private Web A/B work is included. No native-host, human or independent receiver acceptance is claimed.

## Use new inputs from a terminal

```sh
python3 review.py list
python3 review.py example applicant > my-input.json
```

Edit the complete JSON object in a text editor. Change `debt` to `3910` for a monthly residual of −260 instead of 2,390. Use `null` to withhold an optional value or `0` to supply a known zero. Keep Studio dollars as decimal strings. All other numeric fields use integers. Then run the following commands.

```sh
python3 review.py run applicant --input my-input.json --out my-result
python3 review.py verify my-result
python3 review.py verify my-result/run.kpb.json
```

The folder check also inspects raw files next to the record. A standalone record contains those file bytes. Omit `--out` for a new directory inside `.work/`. Use new paths each time. A valid run may return a **domain refusal**, for example HOLD. A malformed input or broken verification exits nonzero.

## Reproduce the evidence

```sh
python3 review.py smoke --out evidence
python3 review.py verify evidence
python3 -B -m unittest discover -s tests -v
```

[The executable contract](contracts/evidence.json) specifies 43 runs, 141 expected values and 47 comparisons of retained facts. Smoke opens results in reverse order, exercises three additional source paths and runs the published suites, the original Outcome replay and the Field Lab check. It writes `manifest.json` only after success. Verification rebuilds the verdict from the files and fresh executions, including the upstream regressions. Do not reuse an incomplete evidence folder. After the Outcome validity window, generate a fresh set.

- [Independent cases](contracts/independent.json) were selected before reading source examples. [Interface mappings](contracts/MAPPING.md) record substitutions and unsupported questions. Additional probes in the test suite were written after inspection.
- The harness owns portable records for all seven demos. It does not add upstream persistence. Outcome OS has variable job IDs and times. A fresh job must match the saved semantic result, and a separate process must reproduce the **saved job's own** Word bytes. Other outputs must match byte for byte.
- Checks cover the local runtime inventory, public commit-to-tree binding, every file, applicable published checksum lists, declared range hashes and available unchanged blob IDs. A reported historical source identity or private history is not independently verified.
- Integrity checks detect inconsistency relative to this trusted copy. They cannot prove authorship, timestamps or resistance to a party who replaces both data and checks. Check the ZIP SHA-256 against a separately received value.

### Optional browser tests

With Python Playwright and a working Chromium already installed, run `python3 -B tests/browser.py --out browser-evidence`. Set `CHROMIUM_PATH` if needed. These tests use disposable profiles and loopback requests. They edit inputs in every exercise, inspect real downloads, launch the original interfaces, restart the server and browser, and reject a changed file. They produce screenshots and a separate `browser.json`. Browser verification is separate from CLI smoke.

### Candidate maintenance

All work is additive under `harness/`. `RUNTIME.sha256` freezes the CLI, web assets, adapters and contracts. After an intentional reviewed code change, update this inventory with `python3 -B tools/release.py --freeze`, review the diff and rerun the tests. Never refresh it to silence a failed verification. From a clean Git candidate, `python3 -B tools/release.py --zip /path/to/new.zip` exports only allowlisted, committed harness files plus `RELEASE.json`. No upstream repository, local cache, credentials, history or run output is bundled.
