import {get, make, link, icon, empty, primary, renderFacts, viewsTitle} from './display.js';

let catalog;
let lane;
let current;
let sequence = 0;
const drafts = new Map();
const latest = new Map();
const urls = [];
const recent = [];
const ledgerCases = {
  full:{}, open:{coverage:'partial'}, gap:{posting:'-776.00'},
  absent:{posting:null,closing:'9810.00'}, missing:{opening:null}
};
function obsolete() {
  ++sequence;
  lock(false);
  retire();
}
function remember(packet,raw) {
  const earlier = recent.findIndex(item => item.packet.revision === packet.revision);
  if (earlier !== -1) recent.splice(earlier,1);
  recent.unshift({packet,raw});
  recent.splice(12);
  latest.set(packet.lane,{packet,raw});
}
function recovery(label = 'Reopen last verified run') {
  const item = latest.get(lane.key);
  if (!item) return;
  const button = make('button',label + ' · ' + item.packet.revision.slice(0,8),'text-button restore');
  button.onclick = () => submit(true,new Blob([item.raw]));
  get('result').append(button);
}

const digits = n => String(n).padStart(2, '0');
const source = key => catalog.sources[key];

function error(message) {
  get('error').hidden = !message;
  get('error').textContent = message || '';
  if (message) get('error').scrollIntoView({block:'nearest'});
}
function speak(message) {
  get('announce').textContent = message;
}
function status(text, state = '') {
  get('status').textContent = text;
  get('status').dataset.state = state;
}
function retire() {
  if (get('dialog').open) get('dialog').close();
  get('modal-content').replaceChildren();
  current = null;
  get('variation').hidden = true;
  get('variation').onclick = null;
  while (urls.length) URL.revokeObjectURL(urls.pop());
  get('result').replaceChildren();
}
function idle(dirty = false) {
  retire();
  const [title,description] = empty[lane.key];
  get('result').append(get('empty').content.cloneNode(true));
  get('empty-heading').textContent = dirty ? 'Inputs changed' : title;
  get('empty-copy').textContent = dirty ? 'Run the edited inputs to unlock a new result. Earlier downloads are hidden.' : description;
  const last = latest.get(lane.key);
  if (!dirty && last) {
    get('empty-heading').textContent = 'Last run in this tab';
    get('empty-copy').textContent = 'These inputs are retained in memory. Verify the earlier files or run the exercise again.';
    const restore = make('button', undefined, 'text-button restore');
    restore.append(icon('open'), 'Reopen ' + last.packet.revision.slice(0,10));
    restore.onclick = () => submit(true, new Blob([last.raw]));
    get('empty-copy').after(restore);
  }
  if (dirty && last) recovery('Restore verified inputs');
  status(dirty ? 'Edited' : last ? 'Retained inputs' : 'Not run');
}
function lock(busy) {
  get('form').setAttribute('aria-busy', busy);
  // Keep the draft editable while a slow response is in flight.
  get('run').disabled = busy;
  get('open-file').disabled = false;
  get('run').replaceChildren(busy ? 'Working…' : lane.action, icon('arrow'));
}

const paths = {buyer:'buying', applicant:'funding', trading:'timeline'};
const stages = ['timeline','context','entry','reveal'];
const names = ['Intent', 'Context', 'Entry', 'Reveal'];
const rootLanes = () => catalog.lanes.filter(item => !item.parent);
const byKey = key => catalog.lanes.find(item => item.key === key);

function navigation(parent) {
  const bar = get('paths');
  bar.replaceChildren();
  bar.hidden = !paths[parent] && parent !== 'outcome';
  if (bar.hidden) return;
  const add = (target, label) => {
    const a = make('a',label);
    a.href = '#' + target;
    if (target === lane.key || target === 'timeline' && stages.includes(lane.key))
      a.setAttribute('aria-current','page');
    a.onclick = e => {
      if (!e.ctrlKey && !e.metaKey && !e.shiftKey && a.hash !== '#' + lane.key) obsolete();
    };
    bar.append(a);
  };
  if (parent === 'outcome') {
    bar.append(make('span','Try a decision'));
    for (const [key,title] of [['buying','Compare offers'],['funding','Check cash'],['timeline','Stage a timeline']])
      add(key,title);
  } else {
    add(paths[parent],byKey(paths[parent]).title);
    add(parent, {buyer:'RAM check',applicant:'Cash check',trading:'Quick replay'}[parent]);
  }
  if (stages.includes(lane.key)) {
    const steps = make('ol',undefined,'steps');
    names.forEach((n,i) => {
      const li = make('li',(i+1) + ' ' + n);
      if (stages[i] === lane.key) li.setAttribute('aria-current','step');
      steps.append(li);
    });
    bar.append(steps);
  }
}

function historyPanel(values) {
  const panel = get('prior-stage');
  panel.hidden = !lane.fields.trail;
  panel.replaceChildren();
  if (panel.hidden) return;
  const rows = JSON.parse(values.trail);
  const first = rows[0].input;
  panel.append(make('strong',first.label + ' · plan ' + rows[0].seal.slice(0,10)),
    make('p','Fast F1–F3 · ' + [first.p9,first.p10,first.p11].join(' / ') +
      '   ·   Slow S1–S3 · ' + [first.p7,first.p9,first.p11].join(' / ')),
    make('p','C1 / C2 · ' + first.c1 + ' / ' + first.c2 +
      (rows.length>1 ? '   ·   C3 · ' + (rows[1].input.c3 ?? 'UNKNOWN') : '')),
    make('p','Intent · ' + first.action + '   ·   ' + first.units + ' units / cap ' + first.cap +
      '   ·   risk ' + first.risk + '¢ + fee ' + first.fee + '¢ per unit'));
  if (rows.length > 2)
    panel.append(make('p','Entry · ' + rows[2].input.action + '   ·   ' + rows[2].input.call + ' budget'));
}

function advance(packet) {
  if (!validSelection(packet)) return idle(true);
  const {next,continuation} = packet.result;
  const values = {trail:continuation};
  // Never reuse the next stage of a different plan. Its saved run stays in Recent.
  drafts.set(next,values);
  if (latest.get(next)?.packet.inputs.trail !== continuation) latest.delete(next);
  history.pushState(null,'','#' + next);
  selectLane(next,values);
  get('question').focus();
  get('input-' + Object.keys(lane.fields)[1]).focus();
  get('question').scrollIntoView({block:'start'});
}

function fillFields(values) {
  historyPanel(values);
  get('reset').hidden = !!lane.fields.trail;
  const entries = Object.entries(lane.fields);
  const ledger = lane.key === 'ledger';
  get('presets').hidden = !ledger;
  get('fields').classList.toggle('ledger',ledger);
  get('fields').replaceChildren();
  if (ledger) {
    const match = Object.entries(ledgerCases).find(([,changes]) =>
      entries.every(([k,s]) => (values && Object.hasOwn(values,k) ? values[k] : s.value) ===
        (Object.hasOwn(changes,k) ? changes[k] : s.value)));
    get('example').value = match?.[0] || 'custom';
  }
  for (const [key,spec] of entries) {
    if (spec.type === 'link') {
      const prior = make('input');
      prior.type = 'hidden';
      prior.id = 'input-' + key;
      prior.name = key;
      prior.value = values[key];
      get('fields').append(prior);
      continue;
    }
    const trade = ledger && /^f[123]/.test(key);
    const wide = key === 'scope' || spec.type === 'text' && (spec.max >= 100 || key === 'quote');
    const label = make('label', undefined, 'field' + (wide ? ' wide' : ''));
    const caption = make('span',spec.label);
    if (trade) label.classList.add('trade');
    const box = make('span', undefined, 'control');
    const input = make(spec.type === 'select' ? 'select' : 'input');
    input.id = 'input-' + key;
    input.name = key;
    input.setAttribute('aria-label',spec.label);
    input.setAttribute('aria-describedby','hint');
    if (spec.type === 'select') {
      for (const [val,txt] of Object.entries(spec.options)) input.add(new Option(txt,val));
    } else {
      input.type = ['money','usd'].includes(spec.type) ? 'text' : spec.type;
      if (spec.type === 'number' || spec.type === 'date') {
        input.min = spec.min;
        input.max = spec.max;
        input.step = 1;
        if (spec.type === 'number') input.inputMode = 'numeric';
      } else {
        // Do not let maxlength silently trim a pasted amount or owner instruction.
        if (spec.type === 'usd') {
          input.inputMode = spec.debit ? 'text' : 'decimal';
          input.pattern = (spec.debit ? '-' : '') + '(0|[1-9][0-9]{0,7})\\.[0-9]{2}';
          input.title = spec.debit ? 'Enter a negative amount such as -42.05, or leave blank.' : 'Use two decimal places, for example 53.00.';
        } else if (spec.type === 'money') {
          input.inputMode = 'decimal';
          input.pattern = '(0|[1-9][0-9]{0,4})(\\.[0-9]{1,2})?';
          input.title = 'Use a dollar amount with at most two decimal places.';
        } else input.minLength = spec.min;
      }
      input.required = !spec.optional;
      if (spec.optional) input.placeholder = spec.debit ? 'None' : 'Unknown';
    }
    input.value = (values && Object.hasOwn(values,key) ? values[key] : spec.value) ?? '';
    box.append(input);
    if (spec.unit && !trade) {
      box.classList.add('has-unit');
      if (spec.unit.length > 3) box.classList.add('long-unit');
      box.append(make('span', spec.unit, 'unit'));
      input.setAttribute('aria-description',spec.unit + (spec.debit ? '. Blank means no observed posting.' : spec.optional ? '. Blank means unknown.' : ''));
    }
    label.append(caption,box);
    get('fields').append(label);
  }
}
function readFields() {
  return Object.fromEntries(Object.entries(lane.fields).map(([key,spec]) => {
    const input = get('input-' + key);
    if (spec.type === 'usd' && !input.value && spec.optional) return [key,null];
    if (spec.type !== 'number') return [key,input.value];
    if (!input.value && spec.optional && !input.validity.badInput) return [key,null];
    if (!/^(0|[1-9][0-9]*)$/.test(input.value)) throw Error('Use a whole number for ' + spec.label + '.');
    return [key,Number(input.value)];
  }));
}

function selectLane(key, values) {
  sequence++;
  const list = rootLanes();
  lane = byKey(key) || list[0];
  if (lane.fields.trail && !values?.trail && !drafts.get(key)?.trail && !latest.get(key)) {
    lane = byKey('timeline');
    history.replaceState(null,'','#timeline');
  }
  const parent = lane.parent || lane.key;
  navigation(parent);
  document.title = lane.title + ' · KPB reviewer';
  const i = list.indexOf(byKey(parent));
  for (const item of get('rail').children) {
    if (item.hash === '#' + parent) item.setAttribute('aria-current','page');
    else item.removeAttribute('aria-current');
  }
  get('mobile-menu').value = parent;
  get('eyebrow').replaceChildren(digits(i+1),make('span','/','separator'),lane.title,
    make('span','/','separator second'),make('span',lane.kind,'category'));
  get('question').textContent = lane.question;
  get('intro').textContent = lane.intro;
  get('original').replaceChildren(lane.original,icon('outside'));
  get('original').href = '/launch/' + (stages.includes(lane.key) ? 'timeline' : lane.key);
  get('hint').textContent = lane.hint;
  get('limit').textContent = lane.limit;
  get('source-pin').textContent = lane.repo + ' @ ' + source(lane.repo).commit.slice(0,10);
  const rt = catalog.runtime;
  get('engine').textContent = 'Fresh process · ' +
    (['outcome','studio'].includes(lane.key) ? 'Node ' + rt.node : 'Python ' + rt.python);
  const next = list[(i+1)%list.length];
  get('next').href = '#' + next.key;
  get('next').replaceChildren('Next · ' + next.title,icon('arrow'));
  fillFields(values || drafts.get(lane.key) || latest.get(lane.key)?.packet.inputs);
  lock(false);
  error();
  idle(!values && drafts.has(lane.key));
}

function bindNavigation() {
  rootLanes().forEach((l,i) => {
    const a = make('a', undefined, 'demo');
    a.href = '#' + l.key;
    a.append(icon(l.key + '-icon'),make('strong',l.title),make('span',l.short));
    get('rail').append(a);
    get('mobile-menu').add(new Option(digits(i+1) + '  /  ' + l.title,l.key));
  });
  document.querySelector('.skip').onclick = e => {
    e.preventDefault();
    get('inputs').focus();
  };
  get('mobile-menu').onchange = e => { obsolete(); location.hash = e.target.value; };
  for (const a of [...get('rail').children,get('next')]) {
    a.addEventListener('click', e => {
      if (!e.ctrlKey && !e.metaKey && !e.shiftKey && a.hash !== '#' + lane.key) obsolete();
    });
  }
  window.addEventListener('hashchange', () => {
    if (!catalog.lanes.some(l => '#' + l.key === location.hash) && location.hash)
      history.replaceState(null,'','#' + lane.key);
    selectLane(location.hash.slice(1));
    get('question').focus({preventScroll:true});
    window.scrollTo({top:0});
  });
}

// Opening another chooser is a new intent, even before the user selects a file.
// Invalidate older replies now so they cannot close this dialog or move its focus.
function yieldToChooser() {
  if (get('form').getAttribute('aria-busy') !== 'true') return;
  obsolete();
  idle(drafts.has(lane.key));
  get('empty-heading').textContent = 'Previous request set aside';
  get('empty-copy').textContent = 'Your inputs are intact. Run them again or choose a saved revision.';
  speak('Previous request set aside. Your inputs are intact.');
}
function modal(title, content) {
  yieldToChooser();
  get('dialog-title').textContent = title;
  get('modal-content').replaceChildren(...content);
  get('dialog').showModal();
  get('dialog').scrollTop = 0;
}
get('dismiss').onclick = () => get('dialog').close();
get('dialog').onclick = event => {
  if (event.target !== get('dialog')) return;
  const box = get('dialog').getBoundingClientRect();
  if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) get('dialog').close();
};
get('help').onclick = () => modal('Local setup', [
  make('h3','Run the portfolio kit'),
  make('p','The complete kit already includes verified sources. Leave its terminal running. To restart, stop it with Ctrl+C, return to the folder containing START_HERE.html and use the command below.'),
  make('pre','python3 -I -S -B launch.py'),
  make('h3','Standalone desk only, without bundled sources'),
  make('p','Use Python 3.12 and Node.js 24. Git and access to the public GitHub repositories are needed for initial setup. There are no packages or API keys.'),
  make('pre','python3 review.py setup\npython3 review.py doctor\npython3 review.py serve'),
  make('p','For offline setup, replace the first command with python3 review.py setup --from /path/to/clones. Open the address printed by the server. Ctrl+C stops the demos.'),
  make('h3','Try a correction'),
  make('p','Run a fictional example, then edit one field and run again. Save run downloads the inputs, pinned source, results and actual files in one .kpb.json. Open saved run checks it against a fresh process. Keep the same runtime versions and harness.'),
  make('p','The original demos open separately and start with their own examples. Their local sessions do not inherit these inputs. The Outcome OS permission lasts one day. Save the Word file while the permission is valid.'),
  make('h3','Check the evidence in a separate checkout'),
  make('pre','python3 review.py smoke --out evidence\npython3 review.py verify evidence'),
  make('p','Each output directory must be new. Receipt checks establish consistency, not authorship. Use fictional values only. No deployment, native host, live model, trading or credit approval is involved.'),
  make('p','Reconciliation uses three trades. In the portfolio kit, open KPB Quant Tear Sheet from Start Here for fills and daily equity.'),
]);

function sources(active) {
  const contents = [
    make('p','These public Git trees were checked locally against pinned main revisions. The links below open local files unless marked GitHub.'),
  ];
  const list = [...rootLanes().map(l => lane.parent === l.key ? lane : l), {repo:'portfolio-reviewer',title:'Historical harness pin',
    source:'This historical tree stays fixed for provenance. The current integration starts from 937de4ac60. See contracts/decisions.txt for the three active changes.',
    limit:'Historical Outcome OS A · ' + catalog.historicalOutcome.commit + '. The active browser release is listed separately.'},
    {repo:'showcase', title:'Portfolio showcase',
    source:'The public case index provides context. It has no executable runner or source manifest.',
    limit:'This desk uses historical source pins. The portfolio kit lists separate current editions.'}];
  for (const item of list.sort((a,b) => Number(b.key===active) - Number(a.key===active))) {
    const pin = source(item.repo);
    const details = make('details');
    details.open = item.key === active;
    details.append(make('summary',item.title + ' · ' + pin.commit.slice(0,10)),make('p',item.source),make('p',item.limit));
    details.append(make('pre',pin.repository + '\nmain  ' + pin.commit + '\ntree  ' + pin.tree +
      '\n' + pin.files + ' files · ' + pin.checksumRows + ' checksum rows · ' + pin.rangeHashes + ' mapped ranges · ' + pin.blobIds + ' blob IDs'));
    if (item.command) {
      details.append(make('p','Original command from the repository root'),make('pre',item.command));
    }
    const links = make('div', undefined, 'source-links');
    const doc = (path, name) => link(name, '/source/' + item.repo + '/' + path);
    links.append(doc('README.md','README'));
    if (item.entry) {
      links.append(doc(item.entry,'Runner source'),doc(item.manifest,'Provenance'));
      if (item.key !== 'ledger') links.append(doc('SHA256SUMS','Checksums'));
    } else if (item.repo === 'portfolio-reviewer') {
      links.append(doc('RELEASE.json','Historical release'),doc('contracts/main.txt','Original pins'));
    } else links.append(doc('REVIEW.md','Review guide'));
    links.append(link('GitHub ↗','https://github.com/' + pin.repository + '/tree/' + pin.commit));
    details.append(links);
    contents.push(details);
  }
  contents.push(make('p','The source maps describe earlier work. Only the files in the public editions were checked here.'),
    make('code','Harness SHA-256 · ' + catalog.harness, 'hash'));
  modal('Sources & limits',contents);
}
get('versions').onclick = () => sources(lane.key);
get('scope-button').onclick = () => sources(lane.key);

function validSelection(packet) {
  if ((location.hash && location.hash !== '#' + packet.lane) || packet !== current || packet.lane !== lane.key || !get('form').checkValidity()) return false;
  try {
    const inputs = readFields();
    return Object.keys(inputs).every(k => inputs[k] === packet.inputs[k]);
  } catch { return false; }
}
function download(title, name, url, packet, classes = '') {
  const a = make('a', undefined, classes);
  a.download = packet.lane + '-' + packet.revision.slice(0,12) + '-' + name;
  a.href = url;
  a.append(icon('download'),title);
  a.addEventListener('click', e => {
    if (!validSelection(packet)) {
      e.preventDefault();
      get('dialog').close();
      if (packet !== current) return;
      idle(true);
      error('The selection changed. Run the current inputs before downloading.');
    }
  });
  return a;
}
function urlFor(content,type) {
  const url = URL.createObjectURL(new Blob([content], {type}));
  urls.push(url);
  return url;
}
function inspect(packet, downloads, binaries) {
  const content = [make('h3','Revision ' + packet.revision.slice(0,12)),
    make('p',lane.source),make('p',lane.limit),
    make('pre',packet.source.repository + '\ncommit  ' + packet.source.commit + '\ntree    ' + packet.source.tree +
      '\nrun     ' + packet.revision + '\nharness ' + packet.harness +
      '\nPython ' + packet.runtime.python + ' · Node ' + packet.runtime.node),make('h3','Files & SHA-256')];
  for (const [name, data] of Object.entries(packet.artifacts)) {
    const row = make('div',undefined,'file-row');
    row.append(download(name,name,downloads[name],packet),make('code',data.sha256,'hash'));
    const details = make('details');
    if (name.endsWith('.docx')) {
      const word = packet.result.wordReadback;
      details.open = true;
      details.append(make('summary','Read the first Word file · r' + word.revision));
      details.append(make('p','Text extracted from word/document.xml. The work ID, revision, artifact hash and approved file digest matched.'));
      details.append(make('pre', word.paragraphs.join('\n')));
    } else if (/\.(pdf|zip)$/.test(name)) {
      details.append(make('summary','Binary file · ' + binaries[name].byteLength.toLocaleString('en-US') + ' bytes'));
      details.append(make('p',name.endsWith('.zip') ?
        'This archive contains all five packets. See replay.json and pin.txt for independent replay.' :
        'Statement for the documented withdrawal. Check W1 on line 7 and balances on lines 8 and 9.'));
    } else {
      const raw = new TextDecoder('utf-8',{fatal:true}).decode(binaries[name]);
      details.append(make('summary',name.endsWith('.html') ? 'Read HTML source' : 'Read file'));
      details.append(make('pre',raw));
    }
    row.append(details);
    content.push(row);
  }
  content.push(make('h3','Submitted inputs'),make('pre',JSON.stringify(packet.inputs,null,2)),
    make('h3','Source results and adapter checks'),make('pre',JSON.stringify(packet.result,null,2)));
  modal(lane.title + ' · Inspect run', content);
}

async function presentation(raw) {
  const packet = JSON.parse(raw);
  const demo = catalog.lanes.find(l => l.key === packet.lane);
  if (!demo || packet.harness !== catalog.harness || source(demo.repo).commit !== packet.source.commit ||
      source(demo.repo).tree !== packet.source.tree) throw Error('Version mismatch. Reload this page and check setup.');
  const binaries = {};
  for (const [name, file] of Object.entries(packet.artifacts)) {
    const bytes = Uint8Array.from(atob(file.base64), c => c.charCodeAt(0));
    const hash = await crypto.subtle.digest('SHA-256',bytes);
    const digest = [...new Uint8Array(hash)].map(n => n.toString(16).padStart(2,'0')).join('');
    if (digest !== file.sha256) throw Error('Downloaded bytes do not match the source response.');
    binaries[name] = bytes;
  }
  return {packet,binaries,raw};
}

// A shortcut changes one real form field and follows the same validation and execution path.
function offerVariation(packet) {
  const v = packet.inputs;
  let change;
  switch (packet.lane) {
    case 'outcome': {
      const fit = v.limit - v.other;
      change = v.other === null ? ['other',0,'Set Juniper to zero'] :
        fit >= 0 && fit !== v.initial && fit !== v.corrected ? ['corrected',fit,'Set Cobalt to ' + fit] :
        ['other','','Withhold Juniper’s count'];
      break;
    }
    case 'ledger':
      change = v.coverage === 'complete' ? ['coverage','partial','Withhold cash classification'] :
        ['coverage','complete','Mark coverage complete'];
      break;
    case 'buyer':
      change = v.offer === v.target ? ['target',v.offer === 'A' ? 'B' : 'A','Switch the target'] :
        ['target',v.offer,'Match the selected offer'];
      break;
    case 'applicant':
      change = v.debt === null ? ['debt',0,'State zero obligations'] :
        v.debt === 3910 ? ['debt','','Withhold obligations'] : ['debt',3910,'Set obligations to 3,910'];
      break;
    case 'sme':
      change = v.advance < v.due ? ['advance','2031-04-30','Move the advance to April 30'] :
        v.advance === '2031-04-01' ? ['advance','2031-04-16','Move the advance to April 16'] :
        ['advance','2031-04-01','Move the advance to April 1'];
      break;
    case 'trading':
      change = v.fill === null ? ['fill',7310 + v.fee,'Set fill to entry plus fee'] :
        ['fill','','Withhold the closing fill'];
      break;
    case 'studio':
      change = v.checkedReview === 17 ? ['checkedReview',1,'Try 1 minute of review'] :
        ['checkedReview',17,'Try 17 minutes of review'];
      break;
    case 'receipt':
      change = v.tree === 'same' ? ['tree','changed','Change the proposed tree'] :
        ['tree','same','Restore the review tree'];
      break;
  }
  if (!change) return;
  const [key,value,caption] = change;
  const button = get('variation');
  button.hidden = false;
  button.replaceChildren(icon('reset-icon'),caption + ' and rerun');
  button.onclick = () => {
    if (!validSelection(packet)) return idle(true);
    const input = get('input-' + key);
    input.value = value;
    input.dispatchEvent(new Event('input',{bubbles:true}));
    get('form').requestSubmit();
  };
}

function show({packet,binaries,raw}, reopened) {
  retire();
  current = packet;
  const downloads = {};
  for (const [name,bytes] of Object.entries(binaries)) {
    const type = name.endsWith('.docx') ? 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' :
      name.endsWith('.zip') ? 'application/zip' : name.endsWith('.pdf') ? 'application/pdf' :
      name.endsWith('.html') ? 'text/html' : name.endsWith('.json') ? 'application/json' : 'text/plain';
    downloads[name] = urlFor(bytes,type);
  }
  const prior = reopened ? null : latest.get(packet.lane)?.packet;
  const title = renderFacts(packet,prior,lane.fields);
  remember(packet,raw);
  offerVariation(packet);
  if (packet.result.next && stages.includes(packet.lane)) {
    const go = make('button',undefined,'button primary continue');
    go.type = 'button';
    go.append('Next · ' + byKey(packet.result.next).title, icon('arrow'));
    go.onclick = () => advance(packet);
    get('result').append(go);
  }
  const actions = make('div',undefined,'actions');
  const [file,caption] = primary[packet.lane];
  if (downloads[file]) actions.append(download(caption,file,downloads[file],packet,'button secondary'));
  else if (downloads['refusal.txt']) actions.append(download('Refusal','refusal.txt',downloads['refusal.txt'],packet,'button secondary'));
  if (packet.lane === 'ledger') {
    const file = downloads['review.zip'] ? 'withdrawal.pdf' : 'calculation.json';
    actions.append(download(downloads['review.zip'] ? 'Source PDF' : 'Calculation JSON',file,downloads[file],packet,'button secondary'));
  }
  if (packet.lane === 'buying')
    actions.append(download('Editable case','case.json',downloads['case.json'],packet,'button secondary'));
  if (packet.lane === 'studio') {
    actions.append(download('Comparison JSON','comparison.json',downloads['comparison.json'],packet,'button secondary'));
  }
  actions.append(download('Save run','run.kpb.json',urlFor(raw,'application/json'),packet,'button secondary'));
  const details = make('button',undefined,'text-button inspect');
  details.type = 'button';
  details.append(icon('sheet'),'Inspect run & files',make('code',packet.revision.slice(0,9)));
  details.onclick = () => inspect(packet,downloads,binaries);
  const inputs = download('CLI inputs','inputs.json',downloads['inputs.json'] ||
    urlFor(JSON.stringify(packet.inputs,null,2) + '\n','application/json'),packet,'text-button export-input');
  get('result').append(actions,details,inputs);
  status(reopened ? 'Reopened & verified' : 'Fresh run','complete');
  speak((reopened ? 'Reopened. ' : 'Run complete. ') + title);
  get('out-heading').focus({preventScroll:true});
  get('output').scrollIntoView({block:'nearest'});
}
async function hash(bytes) {
  const result = await crypto.subtle.digest('SHA-256',bytes);
  return Array.from(new Uint8Array(result), x => x.toString(16).padStart(2,'0')).join('');
}
const encode = text => new TextEncoder().encode(text);

async function exchange(path, body) {
  const requestId = crypto.randomUUID();
  const res = await fetch(path, {method:'POST', headers:{
    'Content-Type':'application/json', 'X-Review-Request':requestId}, body});
  const bytes = await res.arrayBuffer();
  const raw = new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);
  if (!res.ok) throw Error(JSON.parse(raw).error);
  const [sent,received] = await Promise.all([hash(body),hash(bytes)]);
  if (res.headers.get('X-Review-Request') !== requestId ||
      res.headers.get('X-Request-SHA256') !== sent || res.headers.get('X-Result-SHA256') !== received ||
      (path === '/api/reopen' && received !== sent))
    throw Error('The response does not match this request. Check the file and try again.');
  return raw;
}

async function submit(reopen, file, importing = false) {
  const ticket = ++sequence;
  const active = lane.key;
  error();
  retire();
  lock(true);
  status('Checking…','busy');
  const message = importing ? 'Checking editable inputs…' : reopen ?
    'Reopening files and rerunning the source…' : 'Verifying sources and running a fresh process…';
  get('result').append(make('p',message,'description'));
  speak(message);
  try {
    if (file && file.size > (importing ? 16384 : 1500000))
      throw Error(importing ? 'Choose input JSON under 16 KB.' : 'Choose an original .kpb.json under 1.5 MB.');
    const body = file ? await file.arrayBuffer() : encode(JSON.stringify({lane:active,inputs:readFields()}));
    if (ticket !== sequence) return;
    const raw = await exchange(importing ? '/api/inputs/' + active : reopen ? '/api/reopen' : '/api/run',body);
    if (ticket !== sequence) return;
    if (importing) {
      const draft = JSON.parse(raw);
      if (draft.lane !== active) throw Error('Wrong exercise for this draft.');
      fillFields(draft.inputs);
      drafts.set(active,draft.inputs);
      idle(true);
      get('run').focus();
      speak('Inputs loaded. Review the draft and run it.');
      return;
    }
    const display = await presentation(raw);
    if (ticket !== sequence) return;
    const packet = display.packet;
    if (reopen) {
      history.replaceState(null,'','#' + packet.lane);
      selectLane(packet.lane,packet.inputs);
    }
    const now = readFields();
    if (lane.key !== packet.lane || !Object.keys(now).every(k => now[k] === packet.inputs[k]))
      throw Error('Inputs changed before the response arrived. Run the current inputs.');
    drafts.delete(packet.lane);
    show(display,reopen);
  } catch (err) {
    if (ticket !== sequence) return;
    retire();
    status('No download','error');
    const heading = importing ? 'Inputs refused' : reopen ? 'Record refused' : 'Run stopped';
    get('result').append(make('h3',heading,'headline'),
      make('p',err.message || 'Check the local server and retry.','description'));
    const back = make('button','Return to inputs','text-button restore');
    back.onclick = () => get('fields').querySelector('input:not([type=hidden]),select').focus();
    get('result').append(back);
    recovery();
    speak(heading + '. ' + err.message);
    get('out-heading').focus({preventScroll:true});
    get('output').scrollIntoView({block:'nearest'});
  } finally {
    if (ticket === sequence) lock(false);
  }
}

get('form').onsubmit = event => {
  event.preventDefault();
  submit(false);
};
function edited() {
  const draft = Object.fromEntries(new FormData(get('form')));
  const old = drafts.get(lane.key);
  if (old && get('status').textContent === 'Edited' && !current) {
    drafts.set(lane.key,draft);
    return;
  }
  obsolete();
  error();
  drafts.set(lane.key,draft);
  idle(true);
  speak('Draft changed. Run again before downloading.');
}
get('fields').addEventListener('input', () => {
  get('example').value = 'custom';
  edited();
});
get('example').onchange = e => {
  fillFields(ledgerCases[e.target.value]);
  edited();
};
get('reset').onclick = () => {
  obsolete();
  drafts.delete(lane.key);
  latest.delete(lane.key);
  fillFields();
  idle();
  error();
  speak('Restored the fictional inputs.');
};
get('recent').onclick = () => {
  const rows = [make('p','Reopen one of the last 12 runs in this tab. Each selection verifies the saved file again and replaces the draft for that exercise.')];
  if (!recent.length) rows.push(make('p','No runs yet. Run any exercise to keep its revision here.'));
  for (const {packet,raw} of recent) {
    const item = catalog.lanes.find(l => l.key === packet.lane);
    const button = make('button',undefined,'recent-item');
    const title = viewsTitle(packet);
    button.append(make('b',item.title),make('code',packet.revision.slice(0,12)),make('span',title));
    button.onclick = () => submit(true,new Blob([raw]));
    rows.push(button);
  }
  modal('Recent runs',rows);
};
for (const [button,picker,importing] of [['open-file','picker',false],['import','input-picker',true]]) {
  get(button).onclick = () => {
    yieldToChooser();
    const key = lane.key;
    get(picker).onchange = () => {
      const file = get(picker).files[0];
      get(picker).value = '';
      if (file && key === lane.key) submit(!importing,file,importing);
    };
    get(picker).click();
  };
}
window.addEventListener('pagehide', () => { sequence++; retire(); });
window.addEventListener('pageshow', event => {
  if (event.persisted && lane) { lock(false); idle(true); }
});

async function boot() {
  const response = await fetch('/api/catalog');
  catalog = await response.json();
  if (!response.ok) throw Error(catalog.error);
  bindNavigation();
  selectLane(location.hash.slice(1));
  get('versions').disabled = get('recent').disabled = false;
  get('picker').disabled = false;
  get('desk').hidden = false;
  get('boot').hidden = true;
}
boot().catch(err => {
  get('boot').hidden = true;
  error('Unable to load verified sources. ' + err.message);
});
