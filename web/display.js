// Only presentation. The result and attached files come from fresh public-source processes.
export const get = id => document.getElementById(id);
export function make(tag, text, classes) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (classes) element.className = classes;
  return element;
}
export function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const use = document.createElementNS(ns, 'use');
  svg.setAttribute('class', 'ico');
  svg.setAttribute('aria-hidden', 'true');
  use.setAttribute('href', '#' + name);
  svg.append(use);
  return svg;
}
export function link(title, href, classes = '') {
  const a = make('a', title, classes);
  a.href = href;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  return a;
}

const number = n => n == null ? 'UNKNOWN' : Number(n).toLocaleString('en-US', {maximumFractionDigits:2});
const idr = n => n == null ? 'UNKNOWN' : 'IDR ' + number(n);
const cents = n => n == null ? 'UNKNOWN' : number(n) + ' ¢';
const usd = n => n == null ? 'UNKNOWN' : (n/100).toLocaleString('en-US', {style:'currency', currency:'USD'});
const words = value => value.replaceAll('_',' ').toLowerCase();
const label = value => words(value).replace(/^./, c => c.toUpperCase());

export const empty = {
  buying:['A local edit, three offers','Check the minimum, delivered cost and eligibility separately. Compare the receipt with the editable case.'],
  funding:['Two cash balances','A one-time surplus cannot cover recurring costs. Compare the two versions in the native sheet.'],
  timeline:['Start with intent','Only opening observations are available. The next form opens after recording your intent.'],
  context:['One new observation','Supply C3 now or keep its value unknown. Your entry is still open.'],
  entry:['Before the close','Judge the evidence first. The entry file contains no closing data.'],
  reveal:['An independent ending','Test a different fill and compare the entry seal. An absent fill has no known payoff.'],
  ledger:['Follow one debit', 'Run the ledger, then switch coverage to partial. Compare the known trading profit with the unresolved movement of cash.'],
  outcome:['First file after restart', 'The public kernel will review, correct and reopen the job before releasing the editable Word file.'],
  buyer:['Two separate checks', 'See which offer changed and which charges the quote actually establishes.'],
  applicant:['Upfront and monthly cash', 'Inspect net proceeds, funding gap and monthly household cash on the same worksheet.'],
  sme:['Cash at the due date', 'Compare the spendable balance at production with the closing balance, event by event.'],
  trading:['Entry before payoff', 'The public evaluator locks the t12 assessment before it reveals a simulated outcome.'],
  studio:['A printable comparison', 'Reopen the saved assumptions and check the report against its Studio JSON.'],
  receipt:['A proposed update', 'Review the CLI response, the proposed index and what happens on an identical retry.'],
};

export const primary = {
  buying:['receipt.json','Buyer receipt'], funding:['sheet.json','Loan sheet'],
  timeline:['intent.json','Intent JSON'], context:['decision.json','Decision form'],
  entry:['entry.json','Entry JSON'], reveal:['review.json','Review JSON'],
  ledger:['review.zip','Review ZIP'],
  outcome:['handoff.docx','Word file'], buyer:['buyer-check.json','Buyer JSON'],
  applicant:['worksheet.json','Worksheet'], sme:['order-ledger.json','Ledger JSON'],
  trading:['synthetic-replay.json','Process JSON'], studio:['comparison.html','Print report'],
  receipt:['proposed-index.json','Index JSON'],
};

function outcome(r) {
  const s = r.after;
  if (r.status === 'HELD') return {
    title:'A count is missing',
    rows:[['Juniper','UNKNOWN'],['Known subtotal', number(s.total)],['Review', 'Blocked · ' + r.blocks.unresolvedReview],['Approval','Blocked · ' + r.blocks.unresolvedApproval]],
    note:'The source held the job before correction. No Word file was released.',
  };
  return {
    title:number(r.before.total) + ' → ' + number(s.total) + ' latches',
    rows:[['Capacity', number(s.limit)],['Juniper · retained', number(s.rows[1].value)],
      ['Sable · excluded', number(s.rows[2].value)], ['Old approval','Rejected · ' + r.blocks.staleApproval],
      ['Revoked assignment','Rejected · ' + r.blocks.revokedGrant]],
    note:r.decision + ' Word r' + s.revision + ' matches the new approval.',
  };
}

function buyer(r) {
  const [a,b] = r.proposal.offers;
  const change = offer => number(offer.minimum_ram_gb_before) + ' → ' + number(offer.minimum_ram_gb_after) + ' GB';
  const charge = r.quote ? idr(r.quote.other_required) : 'Quote rejected';
  return {
    title:r.proposal.status === 'APPLIED' ? 'Scoped edit applied' : 'Proposal held',
    rows:[['Offer A minimum',change(a)],['Offer B minimum',change(b)],
      ['Other required charge',charge],['Printed total',r.quote ? idr(r.quote.quoted_total) : 'Rejected']],
    note:r.proposal.reason + ' ' + (r.quoteError ? 'Separately, the parser rejected the quote. See the source response.' :
      r.quote.missing.length ? 'The total cannot establish a missing charge.' :
      'All quote components are present. Cost admission is outside this edition.'),
  };
}

function applicant(r) {
  const review = r.review;
  const x = review.arithmetic;
  const gap = x.cash_gap_after_upfront_fees_idr;
  const monthly = x.monthly_cash_after_stated_costs_idr;
  const funding = gap === 0 ? 'Exact funding match' : gap < 0 ? 'Funding surplus' : 'Funding gap';
  return {
    title:gap > 0 && monthly < 0 ? 'Short at payout and each month' : label(review.status),
    rows:[['Net after fee', idr(x.net_cash_after_upfront_fees_idr)],
      [funding, idr(gap == null ? null : Math.abs(gap))],
      [monthly < 0 ? 'Monthly shortfall' : 'Monthly cash left', idr(monthly == null ? null : Math.abs(monthly))],
      ['Credit approval','Not evaluated']],
    note:review.reasons?.length ? 'Quote held. ' + review.reasons.map(label).join(', ') + '.' :
      gap == null || monthly == null ? 'The calculation withheld arithmetic because evidence is missing or unsupported.' :
      'The public adapter also refused a fee change based on a stale revision.',
  };
}

function sme(r) {
  const cash = r.make.cash;
  return {
    title:cash ? 'At payment · ' + idr(cash.at_cost) : 'Cash evidence needed',
    rows:[['Reported balance', idr(r.liquidity.reported)], ['Available at opening',idr(r.liquidity.at_open)],
      ['Largest gap',idr(cash?.gap)], ['Closing cash',idr(cash?.end)], ['Order review',label(r.decision)]],
    note:cash ? 'Production cash path · ' + words(cash.state) + '. ' +
      (cash.first_gap ? 'First gap on ' + cash.first_gap + '. ' : '') + 'See the dated events in the ledger.' :
      r.issues.includes('cash_proof') ? 'Unverified rights prevent the reported balance from becoming spendable cash.' :
      'No receipt amount was supplied. Closing cash is withheld.',
  };
}

function trading(r) {
  const size = r.entry.process.size_review;
  const none = r.outcome.state === 'NO_POSITION';
  return {
    title:none ? 'No simulated position' : label(size),
    rows:[['Entry risk used',none ? 'Not applicable' : cents(r.entry.used)],
      ['Entry risk budget',cents(r.entry.budget)],['Net at t12',cents(r.before.net)],
      ['Outcome at t16',r.outcome.state === 'UNKNOWN' ? 'UNKNOWN' : label(r.outcome.state)],['Simulated net',none ? 'Not applicable' : cents(r.outcome.net)]],
    note:'The entry assessment was unchanged after reveal. The evaluator refused a t11 citation of C3, first known at t12.',
  };
}

function studio(r) {
  return {
    title:r.verdict,
    rows:[['Draft net',usd(r.result.a.net)],['Checked net',usd(r.result.b.net)],
      ['Checked usability to lead',r.result.threshold == null ? 'Unreachable' : r.result.threshold + '%'],
      ['Studio revision', 'r' + r.revision + ' · ' + r.sha256.slice(0,9)]],
    note:r.window + ' Open the comparison JSON in Decision Studio to continue.',
  };
}

function receipt(r) {
  if (r.status === 'HOLD') return {
    title:'Proposal refused',
    rows:[['CLI response','HOLD'],['Original index','Unchanged'],['Proposed index','None']],
    note:r.reason,
  };
  return {
    title:'Proposal ready',
    rows:[['Owner',r.lane.owner],['Receipt',r.lane.record.receipt],['Completed',r.lane.done],
      ['Identical retry',r.replay],['Original index','Unchanged']],
    note:'Next action · ' + r.lane.record.next + '. This is a proposal only.',
  };
}

function ledger({period:p,selection:s,receipt,scope,profit_factor_display:rFactor}) {
  const title = {MATCH:'Cash reconciles',UNKNOWN:'Cash evidence incomplete',
    UNEXPLAINED:'Unexplained difference'}[p.status];
  const classification = p.flow_cents == null ? 'UNKNOWN' :
    p.observation_cents == null ? 'No flow' : 'Withdrawal';
  const period = [['Trading P&L · all three',usd(p.full.net_cents)],
    ['Balance change',usd(p.change_cents)],['W1 observed',p.observation_cents == null ? 'None' : usd(p.observation_cents)],
    ['Cash classification',classification],['Net external',usd(p.flow_cents)],
    ['Explained close',usd(p.explained_cents)],['Residual',usd(p.residual_cents)]];
  const selected = [[scope === 'first' ? 'F1 only · T0–T2' : 'All trades · T0–T8',usd(s.net_cents)],
    ['Selected profit factor', rFactor],
    ['Exact ratio · gains / losses', s.pf ?? 'Undefined']];
  const basis = receipt ? 'Five packets verified · ' + receipt.packet + ' · ' + receipt.revision.slice(0,10) :
    'Calculation only. ' + p.build_limit;
  return {title, note:basis, rows:[...period,...selected]};
}

function buying(r) {
  const {answer:a, offers:o, ram_edit:edit} = r;
  const fit = item => label(item.fit) + ' · ' + (item.affordable == null ? 'cost unknown' :
    item.affordable ? 'in budget' : 'over budget');
  const rows = [['RAM edit',label(edit.status)]];
  for (const k of ['A','B','N']) {
    const item = o[k];
    rows.push([k + ' · floor ' + item.minimum_ram_gb + ' GB',fit(item)],
      [k + ' · all-in',idr(item.all_in)]);
    if (k==='A') rows.push(['A · delivered',idr(item.delivered)]);
  }
  const gaps = o.A.evidence_gaps.join(' ');
  return {title:label(a.status) + (a.selected.length ? ' · ' + a.selected.join(' + ') : ''),
    note:[edit.reason,gaps,a.next,'No purchase authorized.'].filter(Boolean).join(' '),rows};
}

function funding(r) {
  const before = r.original, now = r.result.cash;
  const cash = (obj,key) => idr(obj[key]);
  const gap = now.funding_margin_idr, left = now.monthly_remaining_idr;
  const verdict = (n,what) => n == null ? what + ' unknown' :
    n < 0 ? what + ' short' : n === 0 ? what + ' exact' : what + ' positive';
  return {title:verdict(gap,'Payout') + ' · ' + verdict(left,'month'),
    rows:[['Original margin',cash(before,'funding_margin_idr')],['Original month',cash(before,'monthly_remaining_idr')],
      ['Received',idr(now.received_idr)],['Separate fees',idr(now.separate_fees_idr)],
      ['Net after fees',idr(now.net_idr)],['Funding margin',idr(gap)],['Monthly cash',idr(left)],
      ['Sheet versions',String(r.versions)],['Approval',label(r.result.approval)]],
    note:label(r.result.state) + ' · ' + (r.result.checks.map(c=>label(c.code)).join(' · ') ||
      'Check the evidence before proceeding.') + '. A negative value means a shortfall. Zero leaves no buffer.'};
}

function staged(r) {
  const c3 = r.observations.find(item=>item.id==='C3');
  const e = r.entry;
  const rows = [['Episode',r.label],['Intent at t11',label(r.intent)],
    ['Entry price',cents(r.plan.entry)],['C3 at t12',r.stage==='timeline' ? 'Not admitted' : number(c3?.value)]];
  if (e) rows.push(['Action check',label(e.process.action_review)],['Risk budget',cents(e.budget)],
    ['Risk used',e.used==null ? 'No position' : cents(e.used)],['Entry seal',r.entrySeal.slice(0,12)],
    ['Net outcome',r.outcome.state==='NO_POSITION' ? 'No position' : cents(r.outcome.net)]);
  const flags = e?.flags.map(label).join(' · ');
  const note = r.stage === 'reveal' ?
    'The original entry matched on replay. No real order or execution.' :
    'Closing evidence has not been read. Keep this stage with Save run to resume it later.';
  return {title:({timeline:'Intent recorded', context:'Context admitted', entry:'Entry locked',
    reveal:label(r.outcome?.state || 'UNKNOWN')})[r.stage], rows,
    note:(flags ? flags + '. ' : '') + note};
}

const views = {buying,funding,timeline:staged,context:staged,entry:staged,reveal:staged,ledger,outcome,buyer,applicant,sme,trading,studio,receipt};

// Compare matching facts. In particular, a later outcome cannot stand in for entry risk.
function highlights({lane, result:r}) {
  switch (lane) {
    case 'buying': return [['A cost',idr(r.offers.A.all_in)],['A minimum',number(r.offers.A.minimum_ram_gb)],
      ['B minimum',number(r.offers.B.minimum_ram_gb)],['B cost',idr(r.offers.B.all_in)],['Selected',r.answer.selected.join(' + ') || 'None']];
    case 'funding': return [['Margin',idr(r.result.cash.funding_margin_idr)],['Monthly cash',idr(r.result.cash.monthly_remaining_idr)]];
    case 'timeline': case 'context': case 'entry': case 'reveal':
      return [['Entry price',cents(r.plan.entry)],['Entry risk',cents(r.entry?.used)],['Net',cents(r.outcome?.net)]];

    case 'ledger':
      return [['Full trading P&L',usd(r.period.full.net_cents)],['External cash',usd(r.period.flow_cents)],
        ['Residual',usd(r.period.residual_cents)],['Selected profit',usd(r.selection.net_cents)],
        ['Selected closes',number(r.selection.count)],['Balance change',usd(r.period.change_cents)]];
    case 'outcome':
      return [['Cobalt',number(r.after.rows[0].value)],['Juniper',number(r.after.rows[1].value)],
        ['Delivered',number(r.after.rows[2].value)],['Approval',label(r.status)]];
    case 'buyer':
      return [...r.proposal.offers.map(o => ['Offer ' + o.offer + ' minimum',number(o.minimum_ram_gb_after) + ' GB']),
        ['Charge',r.quote ? idr(r.quote.other_required) : 'Rejected']];
    case 'applicant':
      return [['Monthly cash',idr(r.review.arithmetic.monthly_cash_after_stated_costs_idr)],
        ['Net after fee',idr(r.review.arithmetic.net_cash_after_upfront_fees_idr)]];
    case 'sme':
      return [['At payment',idr(r.make.cash?.at_cost)], ['Closing cash',idr(r.make.cash?.end)],
        ['Reported cash',idr(r.liquidity.reported)]];
    case 'trading':
      return [['Entry risk used',r.entry.used === null ? 'No position' : cents(r.entry.used)],
        ['Simulated net',r.outcome.state === 'NO_POSITION' ? 'No position' : cents(r.outcome.net)],
        ['Entry risk budget',cents(r.entry.budget)]];
    case 'studio':
      return [['Draft net',usd(r.result.a.net)], ['Checked net',usd(r.result.b.net)],
        ['Checked contribution',usd(r.result.b.provider)]];
    case 'receipt':
      return [['Validator',label(r.status)],['Proposed owner',r.lane?.owner || 'No proposal'],
        ['Completed work',r.lane?.done || 'No proposal']];
  }
}

function contrast(previous, record, fields) {
  if (!previous || previous.lane !== record.lane) return null;
  if (fields.trail && previous.inputs.trail !== record.inputs.trail) return null;
  const changed = Object.keys(fields).filter(k => previous.inputs[k] !== record.inputs[k]);
  if (!changed.length) return null;
  const note = make('div', undefined, 'compare');
  const first = changed[0];
  const render = v => v === null ? 'UNKNOWN' : fields[first].options?.[v] ?? String(v);
  const change = changed.length > 1 ? changed.length + ' inputs changed' :
    fields[first].label + ' · ' + render(previous.inputs[first]) + ' → ' + render(record.inputs[first]);
  note.append(make('b', change));
  const prior = new Map(highlights(previous));
  const pairs = highlights(record);
  const deltas = pairs.filter(([key,value]) => prior.get(key) !== value);
  const stable = pairs.find(([key,value]) => prior.get(key) === value && value !== 'No proposal');
  for (const delta of deltas) note.append(make('p',delta[0] + ' · ' + prior.get(delta[0]) + ' → ' + delta[1]));
  if (stable) note.append(make('p',stable[0] + ' unchanged · ' + stable[1]));
  return note;
}

export function renderFacts(packet, previous, fields) {
  const view = views[packet.lane](packet.result);
  const root = get('result');
  root.replaceChildren(make('h3', view.title, 'headline'));
  const comparison = contrast(previous, packet, fields);
  if (comparison) root.append(comparison);
  const list = make('dl', undefined, 'facts');
  for (const [key,value] of view.rows) {
    const row = make('div');
    row.append(make('dt',key), make('dd',value,value === 'UNKNOWN' ? 'unknown' : ''));
    list.append(row);
  }
  if (packet.lane === 'ledger') {
    const trades = make('div',undefined,'fills');
    for (const t of packet.result.period.trades) {
      const cell = make('span',t.id);
      cell.append(make('b',usd(t.net_cents)));
      trades.append(cell);
    }
    list.children[7].classList.add('trade-window');
    root.append(trades);
  }
  root.append(make('p', view.note, 'description'),list);
  return view.title;
}

export function viewsTitle(packet) {
  const r = packet.result;
  const title = views[packet.lane](r).title;
  if (packet.lane !== 'ledger') return title;
  return title + ' · ' + usd(r.period.closing_cents) + ' close · ' + (r.scope === 'full' ? 'All trades' : 'F1');
}
