import {get, make, link, icon, empty, primary, renderFacts} from './display.js';

let catalog;
let lane;
let current;
let sequence = 0;
const drafts = new Map();
const latest = new Map();
const urls = [];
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
  status(dirty ? 'Edited' : last ? 'Retained inputs' : 'Not run');
}
function lock(busy) {
  get('form').setAttribute('aria-busy', busy);
  get('fields').disabled = get('reset').disabled = get('run').disabled = get('open-file').disabled = busy;
  get('run').replaceChildren(busy ? 'Working…' : lane.action, icon('arrow'));
}

function fillFields(values) {
  const entries = Object.entries(lane.fields);
  get('fields').replaceChildren();
  for (const [key,spec] of entries) {
    const wide = spec.type === 'text' && (spec.max >= 100 || key === 'quote');
    const label = make('label', undefined, 'field' + (wide ? ' wide' : ''));
    const caption = make('span', spec.label);
    const box = make('span', undefined, 'control');
    const input = make(spec.type === 'select' ? 'select' : 'input');
    input.id = 'input-' + key;
    input.name = key;
    input.setAttribute('aria-label',spec.label);
    input.setAttribute('aria-describedby','hint');
    if (spec.type === 'select') {
      for (const [val,txt] of Object.entries(spec.options)) input.add(new Option(txt,val));
    } else {
      input.type = spec.type === 'money' ? 'text' : spec.type;
      if (spec.type === 'number' || spec.type === 'date') {
        input.min = spec.min;
        input.max = spec.max;
        input.step = 1;
        if (spec.type === 'number') input.inputMode = 'numeric';
      } else {
        input.maxLength = spec.max;
        if (spec.type === 'money') {
          input.inputMode = 'decimal';
          input.pattern = '(0|[1-9][0-9]{0,4})(\\.[0-9]{1,2})?';
          input.title = 'Use a dollar amount with at most two decimal places.';
        } else input.minLength = spec.min;
      }
      input.required = !spec.optional;
      if (spec.optional) input.placeholder = 'Unknown';
    }
    input.value = (values && Object.hasOwn(values,key) ? values[key] : spec.value) ?? '';
    box.append(input);
    if (spec.unit) {
      box.classList.add('has-unit');
      if (spec.unit.length > 3) box.classList.add('long-unit');
      box.append(make('span', spec.unit, 'unit'));
      input.setAttribute('aria-description',spec.unit + (spec.optional ? '. Blank means unknown.' : ''));
    }
    label.append(caption,box);
    get('fields').append(label);
  }
}
function readFields() {
  return Object.fromEntries(Object.entries(lane.fields).map(([key,spec]) => {
    const input = get('input-' + key);
    if (spec.type !== 'number') return [key,input.value];
    if (!input.value && spec.optional && !input.validity.badInput) return [key,null];
    if (!/^(0|[1-9][0-9]*)$/.test(input.value)) throw Error('Use a whole number for ' + spec.label + '.');
    return [key,Number(input.value)];
  }));
}

function selectLane(key, values) {
  sequence++;
  const list = catalog.lanes;
  lane = list.find(l => l.key === key) || list[0];
  document.title = lane.title + ' · KPB reviewer';
  const i = list.indexOf(lane);
  for (const item of get('rail').children) {
    if (item.hash === '#' + lane.key) item.setAttribute('aria-current','page');
    else item.removeAttribute('aria-current');
  }
  get('mobile-menu').value = lane.key;
  get('eyebrow').replaceChildren(digits(i+1),make('span','/','separator'),lane.title,
    make('span','/','separator second'),make('span',lane.kind,'category'));
  get('question').textContent = lane.question;
  get('intro').textContent = lane.intro;
  get('original').replaceChildren(lane.original,icon('outside'));
  get('original').href = '/launch/' + lane.key;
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
  catalog.lanes.forEach((l,i) => {
    const a = make('a', undefined, 'demo');
    a.href = '#' + l.key;
    a.append(icon(l.key + '-icon'),make('strong',l.title),make('span',l.short));
    get('rail').append(a);
    get('mobile-menu').add(new Option(digits(i+1) + '  /  ' + l.title,l.key));
  });
  get('mobile-menu').onchange = e => { location.hash = e.target.value; };
  window.addEventListener('hashchange', () => {
    if (!catalog.lanes.some(l => '#' + l.key === location.hash) && location.hash) return;
    selectLane(location.hash.slice(1));
    get('question').focus({preventScroll:true});
    window.scrollTo({top:0});
  });
}

function modal(title, content) {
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
  make('h3','Start from the extracted folder'),
  make('p','Use Python 3.12 and Node.js 24. Git and access to the public GitHub repositories are needed for initial setup. There are no packages or API keys.'),
  make('pre','python3 review.py setup\npython3 review.py doctor\npython3 review.py serve'),
  make('p','For offline setup, replace the first command with python3 review.py setup --from /path/to/clones. Open the address printed by the server. Ctrl+C stops the demos.'),
  make('h3','Try a correction'),
  make('p','Run a fictional example, then edit one field and run again. Save run downloads the inputs, pinned source, results and actual files in one .kpb.json. Open saved run checks it against a fresh process. Keep the same runtime versions and harness.'),
  make('p','The original demos open separately and start with their own examples. Their local sessions do not inherit these inputs. The Outcome OS permission lasts one day. Save the Word file while the permission is valid.'),
  make('h3','Check the evidence'),
  make('pre','python3 review.py smoke --out evidence\npython3 review.py verify evidence'),
  make('p','Each output directory must be new. Receipt checks establish consistency, not authorship. Use fictional values only. No deployment, native host, live model, trading or credit approval is involved.'),
  make('p','Quant remains at its archive release gate. No runnable edition is included.'),
]);

function sources(active) {
  const contents = [
    make('p','These public Git trees were checked locally against pinned main revisions. The links below open local files unless marked GitHub.'),
  ];
  const list = [...catalog.lanes, {repo:'showcase', title:'Portfolio showcase',
    source:'The public case index provides context. It has no executable runner or source manifest.',
    limit:'Quant is gated. Private web successors and source archives are outside this index.'}];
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
    if (item.entry) links.append(doc(item.entry,'Runner source'),doc(item.manifest,'Provenance'),doc('SHA256SUMS','Checksums'));
    else links.append(doc('REVIEW.md','Review guide'));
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
  if (packet !== current || packet.lane !== lane.key || !get('form').checkValidity()) return false;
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
  const [key,value,caption] = change;
  const button = get('variation');
  button.hidden = false;
  button.replaceChildren(icon('reset'),caption + ' and rerun');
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
      name.endsWith('.html') ? 'text/html' : name.endsWith('.json') ? 'application/json' : 'text/plain';
    downloads[name] = urlFor(bytes,type);
  }
  const prior = reopened ? null : latest.get(packet.lane)?.packet;
  const title = renderFacts(packet,prior,lane.fields);
  latest.set(packet.lane,{packet,raw});
  offerVariation(packet);
  const actions = make('div',undefined,'actions');
  const [file,caption] = primary[packet.lane];
  if (downloads[file]) actions.append(download(caption,file,downloads[file],packet,'button secondary'));
  else if (downloads['refusal.txt']) actions.append(download('Refusal','refusal.txt',downloads['refusal.txt'],packet,'button secondary'));
  if (packet.lane === 'studio') {
    actions.append(download('Comparison JSON','comparison.json',downloads['comparison.json'],packet,'button secondary'));
  }
  actions.append(download('Save run','run.kpb.json',urlFor(raw,'application/json'),packet,'button secondary'));
  const details = make('button',undefined,'text-button inspect');
  details.type = 'button';
  details.append(icon('sheet'),'Inspect run & files',make('code',packet.revision.slice(0,9)));
  details.onclick = () => inspect(packet,downloads,binaries);
  get('result').append(actions,details);
  status(reopened ? 'Reopened & verified' : 'Fresh run','complete');
  speak((reopened ? 'Reopened. ' : 'Run complete. ') + title);
  get('out-heading').focus({preventScroll:true});
  get('output').scrollIntoView({block:'nearest'});
}
async function submit(reopen, file) {
  const ticket = ++sequence;
  error();
  retire();
  lock(true);
  status('Checking…','busy');
  get('result').append(make('p',reopen ? 'Reopening files and rerunning the source…' : 'Verifying source trees and running a fresh process…','description'));
  try {
    if (reopen && file.size > 1500000) throw Error('Choose an original .kpb.json under 1.5 MB.');
    const body = reopen ? await file.arrayBuffer() : JSON.stringify({lane:lane.key,inputs:readFields()});
    const res = await fetch(reopen ? '/api/reopen' : '/api/run', {
      method:'POST',headers:{'Content-Type':'application/json'},body,
    });
    const raw = await res.text();
    if (!res.ok) throw Error(JSON.parse(raw).error);
    const display = await presentation(raw);
    if (ticket !== sequence) return;
    const packet = display.packet;
    if (reopen) {
      history.replaceState(null,'','#' + packet.lane);
      selectLane(packet.lane,packet.inputs);
    } else {
      const now = readFields();
      if (lane.key !== packet.lane || !Object.keys(now).every(k => now[k] === packet.inputs[k]))
        throw Error('Inputs changed before the response arrived. Run the current inputs.');
    }
    drafts.delete(packet.lane);
    show(display,reopen);
  } catch (err) {
    if (ticket !== sequence) return;
    retire();
    status('No download','error');
    get('result').append(make('h3',reopen ? 'Record refused' : 'Run stopped','headline'),
      make('p',err.message || 'Check the local server and retry.','description'));
    speak((reopen ? 'Record refused. ' : 'Run stopped. ') + err.message);
    get('output').scrollIntoView({block:'nearest'});
  } finally {
    if (ticket === sequence) lock(false);
  }
}

get('form').onsubmit = event => {
  event.preventDefault();
  submit(false);
};
get('form').addEventListener('input', () => {
  if (get('fields').disabled) return;
  error();
  const dirty = drafts.has(lane.key);
  drafts.set(lane.key,Object.fromEntries(new FormData(get('form'))));
  if (!dirty || current) idle(true);
});
get('reset').onclick = () => {
  drafts.delete(lane.key);
  latest.delete(lane.key);
  fillFields();
  idle();
  error();
  speak('Restored the fictional inputs.');
};
get('open-file').onclick = () => get('picker').click();
get('picker').onchange = () => {
  const file = get('picker').files[0];
  get('picker').value = '';
  if (file) submit(true,file);
};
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
  get('versions').disabled = false;
  get('picker').disabled = false;
  get('desk').hidden = false;
  get('boot').hidden = true;
}
boot().catch(err => {
  get('boot').hidden = true;
  error('Unable to load verified sources. ' + err.message);
});
