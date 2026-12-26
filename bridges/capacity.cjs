// Exercise public kernel commands. No local implementation of approval or export.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const k = require(path.join(process.argv[2], 'kernel.js'));
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const source = [
  'Capacity: ' + input.limit + ' latches', 'Item | Status | Count',
  'Cobalt | booked | ' + input.initial,
  'Juniper | confirmed | ' + (input.other ?? 'unknown'),
  'Sable | delivered | 11',
].join('\n');
const job = () => k.read().job;
const facts = () => k.capacityInputs(job());
const issue = async (op, payload) => {
  k.select(job());
  return k.command(op, payload);
};
const review = () => issue('reviewCapacity', {basis: job().studio.workContract.basis});

async function reject(status, task) {
  const before = k.read();
  await assert.rejects(task, {status});
  assert.deepEqual(k.read(), before, 'A refused command changed the saved work');
  return status;
}

function shape() {
  const {total, limit, rows, gaps, reviewed} = facts();
  return {revision: job().rev, total, limit: limit.value, reviewed,
    gaps: gaps.length, rows: rows.map(({label, role, value}) => ({label, role, value}))};
}

async function inspect() {
  const w = job();
  k.select(w);
  assert.equal(w.goal, source);
  await k.capacityValidate(w);
  const s = shape();
  assert.equal(s.rows[1].value, input.other);
  assert.equal(s.rows[2].role, 'excluded');
  if (input.other === null) {
    assert.equal(s.gaps, 1);
    assert.equal(s.rows[0].value, input.initial);
    assert.ok(!w.approvalBinding && !w.staged);
  } else {
    assert.equal(s.gaps, 0);
    assert.equal(s.rows[0].value, input.corrected);
    assert.equal(w.artifact.sections[3].body, input.note);
    assert.ok(w.approvalBinding && s.reviewed);
    assert.equal(w.approvalBinding.files.Word, w.staged.files.Word);
    assert.ok(!k.currentAssignment(w));
    const saved = k.read();
    assert.ok(saved.retired && saved.retired.approval !== k.ticket(w).approval);
    await reject(409, () => k.release(saved.retired));
  }
  return s;
}

async function run() {
  if (process.argv[3] === 'inspect') {
    k.restore(fs.readFileSync('state.json', 'utf8'));
    return inspect();
  }
  await k.openList(source);
  const blocks = {};
  if (input.other === null) {
    blocks.unresolvedReview = await reject(409, review);
    blocks.unresolvedApproval = await reject(409, () => issue('approve'));
    return {status: 'HELD', after: await inspect(), blocks};
  }
  await review();
  const note = k.revisionPart(job().studio.workContract.proposal, 'note');
  await issue('editBlock', {blockId: 'note', expectedBlockHash: await k.digest(note), body: input.note});
  const row = facts().rows[0];
  await issue('assign', {field: row.field, type: 'count', unit: row.unit, version: row.version,
    to: 'lead', mode: 'confirm', minutes: 15});
  await issue('approve');
  const before = shape();
  const original = job();
  const old = k.ticket(original);
  const task = await k.assignment();
  assert.equal(task.question, 'Cobalt');
  const changed = {op: 'confirmFact', requestId: k.uid(), field: task.field, unit: task.unit,
    version: task.version, snapshot: task.snapshot, type: task.type, body: String(input.corrected)};
  blocks.wrongItem = await reject(403, () => k.assignment({...changed, field: facts().rows[1].field}));
  blocks.staleSnapshot = await reject(409, () => k.assignment({...changed, snapshot: 'retired'}));
  assert.equal((await k.assignment(changed)).receipt.status, 'applied');
  assert.equal(job().rev, original.rev + 1);
  assert.equal(job().id, original.id);
  assert.ok(!job().staged && !job().approvalBinding && !job().accepted && !facts().reviewed);
  assert.deepEqual(shape().rows.slice(1), before.rows.slice(1));
  blocks.staleApproval = await reject(409, () => k.release(old));
  blocks.beforeReview = await reject(409, () => issue('approve'));
  await issue('revoke', {grant: k.currentAssignment(job()).id});
  blocks.revokedGrant = await reject(403, () => k.assignment());
  if (job().studio.workContract.check.overlap?.length) {
    throw Error('Owner note refers to the prior comparison. Use an unrelated instruction.');
  }
  await review();
  await issue('approve');
  blocks.reusedApproval = await reject(409, () => k.release({...k.ticket(job()), approval: old.approval}));
  const after = await inspect();
  return {status: 'APPROVED_FOR_DOWNLOAD', before, after, note: input.note,
    decision: job().artifact.sections[0].body, blocks};
}

run().then(result => {
  if (process.argv[3] !== 'inspect') {
    fs.writeFileSync('state.json', JSON.stringify(k.read(), null, 2), {flag: 'wx', mode: 0o600});
  }
  process.stdout.write(JSON.stringify(result));
}).catch(error => { console.error(error.message); process.exitCode = 1; });
