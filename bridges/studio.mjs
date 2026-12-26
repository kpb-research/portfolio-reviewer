// Use the published model and its own save/reopen format.
import {readFileSync, writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';
import assert from 'node:assert/strict';

const load = file => import(pathToFileURL(join(process.argv[2], file)).href);
const {initial, parseInput, verdict, reviewText} = await load('model.mjs');
const {snapshot, fromFile, fromLink, equal} = await load('snapshot.mjs');
const {report} = await load('report.mjs');
const input = JSON.parse(readFileSync(0, 'utf8'));
const order = ['value', 'rate', 'draftFee', 'draftReview', 'draftChance', 'draftDelivery',
  'checkedFee', 'checkedReview', 'checkedChance', 'checkedDelivery'];
const values = order.map((key, i) => parseInput(i, String(input[key])));
const id = createHash('sha256').update(JSON.stringify(values)).digest('hex').slice(0, 32);
const snap = equal(values, initial) ? await snapshot(id, 1, values, null)
  : await snapshot(id, 2, values, initial);
const opened = await fromFile(new Blob([snap.body]));
const linked = await fromLink('#' + snap.fragment);
assert.equal(linked.body, opened.body);
const wrong = JSON.parse(snap.body);
wrong.payload.result.advantage += 1;
await assert.rejects(fromFile(new Blob([JSON.stringify(wrong)])), /Unexpected contents/);
writeFileSync('comparison.json', opened.body, {flag: 'wx'});
writeFileSync('comparison.html', report(opened), {flag: 'wx'});
process.stdout.write(JSON.stringify({revision: opened.payload.revision, id, sha256: opened.sha256,
  values, result: opened.payload.result, verdict: verdict(opened.payload.result),
  window: reviewText(values), damagedSnapshot: 'REJECTED'}));
