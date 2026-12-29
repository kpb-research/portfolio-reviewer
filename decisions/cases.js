"use strict";

const $ = id => document.getElementById(id);
const lanes = {
  B: ["Buying", "Compare delivered offers", "Which complete offer meets the requirements at the lowest cost on your chosen basis?"],
  C: ["Credit", "Check an applicant’s budget", "Compare in-date quotes against upfront needs and the minimum monthly balance."],
  D: ["Operating cash", "Check payment dates", "Can operating cash cover each payment when it falls due?"],
  E: ["Trade review", "Review an entry", "Freeze the entry evidence first. Add any closing execution separately."]
};
const hints = {
  B: "Try entering a missing charge, then change a repair cost or a usable dimension. Each offer is one complete item.",
  C: "Supply existing debt separately from non-debt costs. Change a single quote to test the two cash requirements.",
  D: "Enter positive receipts and negative payments. Leave spending rights blank if unconfirmed. Move a receipt past a payment.",
  E: "Use UTC times such as 2027-03-19T10:20Z. Record only what was known at entry. Your note is never a citation."
};
const labels = {
  id: "ID", fit: "Condition check", condition: "Condition", model: "Model or grade", checks: "Condition evidence",
  minimum_ram_gb: "Minimum RAM (GB)", installed_ram_gb: "Installed RAM (GB)", usable_length_m: "Usable length (m)",
  width_cm: "Width (cm)", comparison: "Matched basis and requirements", basis: "Comparison unit", minimum: "Minimum usable output",
  other_costs: "Other costs", need: "Purchase need", reserve: "Reserve from proceeds",
  outside_cash: "Outside cash", other_fees: "Separate fees", monthly_existing_debt: "Existing debt / month",
  monthly_non_debt_costs: "Non-debt costs / month", monthly_take_home: "Take-home / month", minimum_monthly: "Monthly floor",
  valid_through: "Valid through", withheld_upfront: "Withheld upfront", monthly_payment: "Monthly payment",
  date: "Date", amount: "Signed amount", confirmed_spendable: "Confirmed spendable", opening_cash: "Opening bank cash",
  cutoff: "Entry cutoff (UTC)", minutes: "Bar minutes", threshold: "Strict threshold",
  trade: "Trade ID", require_locate: "Locate required", filled: "Order filled", note: "Unverified journal note",
  price: "Price", known_at: "Known by (UTC)", event_at: "Event at (UTC)",
  risk_cap: "Stop risk cap", notional_cap: "Entry notional cap", prior_exposure: "Other gross exposure",
  multiplier: "Value per point per unit", entry_commission: "Entry commission", exit_commission: "Exit commission",
  cost_label: "Other cost type", target: "Target trade", value: "Claimed value", debt_service_pct: "Debt service %",
  as_of:"Assessment date", units:"Units", gross:"Gross payoff", net:"Net payoff", known_by:"Known by (UTC)",
  output: "Usable output", cost_per_output: "Cost per output", opening_spendable: "Opening usable cash",
  lowest_spendable: "Lowest usable cash", closing_spendable: "Closing usable cash", cutoff_utc: "Entry cutoff (UTC)",
  planned_rule: "Plan vs rule", rationale: "Rationale support", required_relation: "Close must be",
  maximum_by_both: "Max units by both caps", usable_before: "Usable before", usable_after: "Usable after"
};
const options = {
  currency: ["USD","EUR","GBP","IDR"], basis: ["unit","m2"], fit: ["","verified","service_required","failed"],
  side: ["long","short"], filled: ["true","false"], require_locate: ["true","false"], confirmed: ["true","false"]
};
const titles = {unit:"Whole unit",m2:"Usable m²",service_required:"Service required",verified:"Verified",
  failed:"Failed",true:"Yes",false:"No","":"Unknown"};
const texts = new Set("id model condition checks comparison note event_at known_at cutoff trade cost_label target".split(" "));
const dates = new Set(["as_of","issued","valid_through","date"]);
const longFields = new Set("checks comparison note cutoff event_at known_at".split(" "));
const clone = value => structuredClone(value);
let examples, lane, book, draft, mode, dirty, busy, previous = [];
let preset = "";

function node(tag, content, cls) {
  const result = document.createElement(tag);
  if (content !== undefined) result.textContent = content;
  if (cls) result.className = cls;
  return result;
}

function button(label, handler, cls) {
  const btn = node("button", label, cls);
  btn.type = "button";
  btn.addEventListener("click", handler);
  return btn;
}

function title(key) {
  return labels[key] || key[0].toUpperCase() + key.slice(1).replaceAll("_"," ");
}

function notify(message = "") {
  $("alert").textContent = message;
  $("alert").hidden = !message;
}

async function request(payload, callback) {
  if (busy) return;
  busy = true;
  document.body.inert = true;
  notify();
  try {
    const response = await fetch("/evaluate", {method:"POST", headers:{"Content-Type":"application/json"},
      body:typeof payload === "string" ? payload : JSON.stringify(payload)});
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.book) throw new Error(data.error || "Could not read this file or request. Check its size and format.");
    callback(data.book);
  } catch (error) {
    notify(error.message);
  } finally {
    busy = false;
    document.body.inert = false;
  }
}

function showResult() {
  const target = $("result");
  target.scrollIntoView({block:"start"});
  // A successful response is rendered while the page is still marked inert.
  requestAnimationFrame(() => target.focus({preventScroll:true}));
}

function markDirty() {
  dirty = true;
  notify();
  const stale = book && mode !== "probe";
  $("banner").hidden = !stale;
  $("banner").textContent = "Unsaved changes. The report below still shows the last saved version.";
  document.querySelectorAll("[data-download]").forEach(b => b.disabled = !!stale);
}

function group(label, open = true, parent = $("fields")) {
  const box = node("details");
  box.open = open;
  box.append(node("summary", label));
  const grid = node("div",undefined,"grid");
  box.append(grid);
  parent.append(box);
  return grid;
}

function addField(grid, obj, key, path, {label, kind, locked, update} = {}) {
  const wide = longFields.has(key);
  const wrap = node("label", label || title(key), wide ? "full" : "");
  const list = options[key] || (kind === "bool" ? ["true","false"] : null);
  const field = node(list ? "select" : wide && !["event_at","known_at","cutoff"].includes(key) ? "textarea" : "input");
  const type = kind || (texts.has(key) ? "text" : dates.has(key) ? "date" : "number");
  if (list) {
    for (const value of list) field.add(new Option(titles[value] ?? value, value));
  } else if (field.tagName === "INPUT") {
    field.type = type;
    if (type === "number") field.step = "any";
  }
  field.value = obj[key] ?? "";
  field.name = path + "/" + key;
  field.disabled = !!locked || (mode === "edit" && ["currency","id"].includes(key));
  field.placeholder = ["event_at","known_at","cutoff"].includes(key) ? "YYYY-MM-DDTHH:MMZ" : "Unknown";
  field.addEventListener("input", () => {
    let raw = field.value;
    // Do not silently round an overprecise number or accept an underflow as a confirmed zero.
    if (type === "number" && !list) {
      const plain = /^-?(?:[0-9]+(?:[.][0-9]{0,4}0*)?|[.][0-9]{1,4}0*)$/;
      field.setCustomValidity(raw && (!plain.test(raw) || Math.abs(Number(raw)) > 999999999)
        ? "Use an ordinary decimal up to 999999999, with at most four decimal places." : "");
      if (!field.validity.valid) {
        markDirty();
        return;
      }
    }
    if (raw === "") obj[key] = null;
    else if (list && ["true","false"].includes(raw)) obj[key] = raw === "true";
    else if (!list && type === "number") obj[key] = Number(raw);
    else obj[key] = raw;
    markDirty();
  });
  if (update) field.addEventListener("change", update);
  wrap.append(field);
  grid.append(wrap);
}

function addFields(grid, obj, keys, path = "") {
  for (const key of keys.split(" ")) addField(grid, obj, key, path);
}

function validFields() {
  const invalid = $("fields").querySelector(":invalid");
  if (!invalid) return true;
  invalid.closest("details").open = true;
  invalid.reportValidity();
  notify(invalid.validationMessage);
  return false;
}

function mutate(action) {
  if (!validFields()) return;
  action();
  markDirty();
  renderFields();
}

function rows(key, caption, names, newRow) {
  const data = draft[key];
  data.forEach((row, index) => {
    const grid = group(caption + " · " + (row.id || index + 1), data.length <= 8 || index === data.length - 1);
    const path = "/" + key + "/" + (row.id || index);
    addFields(grid, row, "id " + names, path);
    if (mode === "start") grid.append(button("Remove " + caption.toLowerCase(), () => mutate(() => data.splice(index, 1)), "full"));
  });
  if (mode === "start") $("fields").append(button("+ Add " + caption.toLowerCase(),
    () => mutate(() => data.push(newRow())), "add"));
}

function businessFields() {
  if (lane === "B") {
    const grid = group("Buyer requirements");
    addFields(grid,draft,"currency budget");
    addField(grid,draft,"basis","",{update:renderFields});
    addFields(grid,draft,"minimum minimum_ram_gb other_costs comparison");
    const measures = draft.basis === "m2" ? "width_cm usable_length_m " : "";
    rows("offers","Offer","condition model installed_ram_gb " + measures + "fit base fees shipping repair checks",
      () => ({id:null,condition:null,model:null,installed_ram_gb:null,width_cm:null,usable_length_m:null,
             fit:null,base:null,fees:null,shipping:null,repair:null,checks:null}));
  } else if (lane === "C") {
    addFields(group("Funding and household"),draft,
      "currency as_of need reserve outside_cash other_fees monthly_take_home monthly_non_debt_costs monthly_existing_debt minimum_monthly");
    rows("quotes","Quote","issued valid_through principal months monthly_payment withheld_upfront",
      () => ({id:null,issued:null,valid_through:null,principal:null,months:null,monthly_payment:null,withheld_upfront:null}));
  } else {
    addFields(group("Opening balance"),draft,"currency date opening_cash confirmed_spendable");
    rows("events","Event","date amount",() => ({id:null,date:null,amount:null}));
  }
}

function tradeFields() {
  const f = draft;
  if (mode === "probe") {
    const grid = group("Proposed evidence");
    addFields(grid,f,"trade target event_at known_at");
    addField(grid,f,"value","",{kind:"text"});
    return;
  }
  if (mode === "close") {
    const grid = group("Full closing execution");
    const last = book.versions.at(-1).action;
    for (const key of ["trade","units","event_at","known_at","price","entry_commission","exit_commission","other_costs","cost_label"]) {
      addField(grid,f,key,"",{locked:last.op === "close" && last.facts[key] !== null});
    }
    return;
  }
  if (mode !== "start") return;
  const first = group("Rule and entry");
  addFields(first,f,"currency trade cutoff side minutes threshold require_locate risk_cap notional_cap units price stop multiplier prior_exposure filled");
  for (const key of ["close","locate"]) {
    const desc = key === "close" ? "Last completed bar" : "Locate";
    const row = f[key];
    const grid = group(desc);
    if (!row) {
      grid.append(button("+ Add source", () => mutate(() => {
        f[key] = {id:key,trade:f.trade,event_at:null,known_at:null,
          ...(key === "close" ? {minutes:f.minutes,price:null} : {confirmed:false})};
      }),"full"));
      continue;
    }
    addFields(grid,row,"id trade event_at known_at " + (key === "close" ? "minutes price" : "confirmed"),"/" + key);
    const match = f.basis.find(c => c.id === row.id);
    grid.append(button(match ? "Update citation" : "Cite observation", () => mutate(() => {
      const current = f.basis.find(c => c.id === row.id);
      const value = key === "close" ? row.price : row.confirmed;
      if (current) current.value = value;
      else f.basis.push({id:row.id,value});
    })), button("Remove source", () => mutate(() => {
      f.basis = f.basis.filter(c => c.id !== row.id);
      f[key] = null;
    })));
  }
  const grid = group("Rationale at entry");
  grid.append(node("p","A citation must match both the source ID and its exact value. Leave the list empty for an unsupported reason.","full"));
  f.basis.forEach((claim,index) => {
    addField(grid,claim,"id","/basis/"+index,{label:"Cited ID"});
    addField(grid,claim,"value","/basis/"+index,{kind:typeof claim.value === "boolean" ? "bool" : "number"});
    grid.append(button("Remove citation",() => mutate(() => f.basis.splice(index,1)),"full"));
  });
  addField(grid,f,"note","");
}
function changedCells() {
  const edits = [];
  function compare(old, next, path) {
    if (Array.isArray(old)) {
      old.forEach((row,i) => compare(row, next[i], path+"/"+row.id));
    } else if (old !== null && typeof old === "object") {
      for (const key of Object.keys(old)) compare(old[key],next[key],path+"/"+key);
    } else if (old !== next) {
      edits.push({path,value:next});
    }
  }
  compare(book.facts,draft,"");
  return edits;
}

function submit(op) {
  if (!validFields()) return;
  let payload;
  if (op === "start") payload = {op,lane,facts:draft};
  else if (op === "close" || op === "probe") payload = {op,book,facts:draft};
  else {
    const changes = changedCells();
    if (!changes.length) return notify("Change a field before saving a new version.");
    payload = {op,book,changes};
  }
  request(payload, saved => {
    if (op === "scenario") remember();
    display(saved);
    showResult();
  });
}

function tradeMode(next) {
  const f = book.facts;
  const last = book.versions.at(-1).action;
  mode = next;
  draft = next === "probe" ? {trade:f.trade,target:f.trade,event_at:null,known_at:null,value:null} :
    last.op === "close" ? clone(last.facts) : {trade:f.trade,units:f.units,event_at:null,known_at:null,price:null,
      entry_commission:null,exit_commission:null,other_costs:null,cost_label:null};
  renderFields();
}

function renderFields() {
  $("fields").replaceChildren();
  const actions = $("actions");
  actions.replaceChildren();
  const header = $("formHead");
  const title = {start:"New worksheet",edit:"Edit inputs",locked:"Entry frozen",probe:"Challenge the entry",close:"Record an exit"};
  const guide = {
    locked:"The cutoff, evidence, claimed rationale and entry are fixed. To change those facts, use New copy.",
    close:"Use UTC times such as 2027-03-19T11:00Z. Supply the full fill and name the other cost (or enter None). Blank price or costs leave net unknown. Enter zero for a confirmed zero cost.",
    probe:"Test a later observation or a different trade. This request cannot modify the frozen entry.",
    edit:hints[lane] + " Use New copy to change IDs or add rows.",
    start:hints[lane]
  };
  header.replaceChildren(node("h2",title[mode]),node("p",guide[mode]));
  if (book) header.append(button("Jump to report",showResult,"compactOnly"));
  if (lane === "E") tradeFields();
  else businessFields();
  if (mode === "start") {
    actions.append(button(lane === "E" ? "Freeze entry" : "Calculate", () => submit("start"),"primary"));
  } else if (mode === "edit") {
    actions.append(button("Save correction",() => submit("correct"),"primary"),
      button("Try scenario",() => submit("scenario")),button("Reset edits",() => display(book)));
  } else if (mode === "locked") {
    if (book.result.payoff.state === "UNKNOWN") actions.append(button("Add closing fill",() => tradeMode("close"),"primary"));
    actions.append(button("Test new evidence",() => tradeMode("probe")));
  } else {
    actions.append(button(mode === "close" ? "Save exit" : "Test evidence",() => submit(mode),"primary"),
      button("Cancel",() => display(book)));
  }
  if (previous.length) actions.append(button("Return to source",restore));
}

function value(x) {
  if (x === null) return "Unknown";
  if (typeof x === "boolean") return x ? "Yes" : "No";
  if (Array.isArray(x)) return x.length ? x.join(", ") : "None";
  return String(x);
}

function metrics(data) {
  const list = node("dl",undefined,"metrics");
  for (const [k,v] of Object.entries(data)) {
    const pair = node("div");
    const label = lane === "E" && k === "basis" ? "Cited sources" : title(k);
    pair.append(node("dt",label),node("dd",value(v)));
    list.append(pair);
  }
  return list;
}

function table(data, order) {
  const container = node("div",undefined,"scroll");
  container.tabIndex = 0;
  const t = node("table");
  const keys = order || [...new Set(data.flatMap(r => Object.keys(r)))];
  const head = t.createTHead().insertRow();
  for (const k of keys) head.append(node("th",title(k)));
  const body = t.createTBody();
  for (const row of data) {
    const tr = body.insertRow();
    for (const k of keys) {
      const content = row[k] === undefined ? "—" : value(row[k]);
      tr.append(node("td",content,content.length > 25 ? "wrapCell" : ""));
    }
  }
  container.append(t);
  return container;
}

function disclosure(label, ...items) {
  const details = node("details");
  details.append(node("summary",label),...items);
  return details;
}

function topLine(result) {
  const s = result.summary;
  if (lane === "B") return metrics({basis:s.basis,budget:s.budget,minimum:s.minimum,selected:s.selected});
  if (lane === "C") return metrics({current_quotes:s.current_quotes,minimum_monthly:s.minimum_monthly,
                                  purchase_need:s.purchase_need,reserve:s.reserve});
  if (lane === "D") return metrics({opening_spendable:s.opening_spendable,peak_gap:s.peak_gap,
                                   closing_spendable:s.closing_spendable,closing_bank:s.closing_bank});
  return metrics({signal:s.signal,rationale:s.rationale,size:s.size,entry_rule:s.entry_rule,
                  risk_to_stop:s.risk_to_stop,entry_notional:s.entry_notional,maximum_by_both:s.maximum_by_both});
}

function worksheetContent() {
  const {result:r, versions} = book;
  const answer = node("section",undefined,"panel answer");
  const modeText = r.scenario ? "What-if scenario" : lane === "E" ? "Frozen entry" : "Worksheet";
  const headline = {
    ASK:"Evidence needed", LEAD:"Leading offer", TIE:"Equal cost", NO_FIT:"No eligible offer",
    SHORT:"Budget shortfall", FITS:"Both requirements met", COMPARE:"Compare current quotes",
    NO_CURRENT_QUOTE:"No current quote", COVERED:"Payments covered", GAP:"Cash gap",
    PASS:"Entry within rule", FAIL:"Entry outside rule", UNKNOWN:"Entry evidence incomplete", NO_POSITION:"No position"
  };
  answer.append(node("div",modeText+" · Version "+versions.length+" · "+r.currency,"eyebrow"),
    node("h2",headline[r.decision] || r.decision),
    node("p",r.explanation,"reason"),topLine(r));
  const content = [answer];
  if (r.payoff) {
    const panel = node("section",undefined,"panel");
    panel.append(node("h2","Outcome · " + r.payoff.state.replaceAll("_"," ")),node("p",r.payoff.reason),
      metrics({gross:r.payoff.gross,costs:r.payoff.costs,net:r.payoff.net}));
    if (r.payoff.exit_at) panel.append(disclosure("Closing execution and charges",metrics(r.payoff)));
    content.push(panel);
  }
  const analysis = node("section",undefined,"panel");
  analysis.append(node("h2",({B:"Offer comparison",C:"Quote worksheet",D:"Dated cash ledger",E:"Evidence at entry"})[lane]));
  if (lane === "B") analysis.append(node("p",r.summary.comparison));
  if (lane === "D") analysis.append(node("p","Same-day receipts settle before payments. All balances project the full schedule."));
  if (lane === "E") analysis.append(node("p",r.summary.trade + " · Cutoff " + r.summary.cutoff_utc));
  const compact = {
    B:["id","eligibility","delivered","output","cost_per_output","reason"],
    C:["id","freshness","decision","payout","funding_margin","monthly_residual","above_floor"],
    D:["date","id","amount","usable_before","usable_after","gap"],
    E:["source","observation","value","event_at","known_by","cited"]
  };
  if (r.rows.length) {
    analysis.append(table(r.rows,compact[lane]));
    if (lane !== "E") analysis.append(disclosure(
      ({B:"All charges and condition checks",C:"Quote details and debt service",D:"Bank and operating balances"})[lane],table(r.rows)));
  } else analysis.append(node("p","No source observations supplied."));
  const details = disclosure(lane === "E" ? "Rule, risk and sizing" : "Calculation details",metrics(r.summary));
  details.open = lane === "E";
  analysis.append(details,node("p",r.guide,"hint"));
  if (r.entry_digest) analysis.append(node("p","Frozen entry SHA-256 · "+r.entry_digest,"hint"));
  content.push(analysis);
  return content;
}

function historyPanel(allowActions) {
  const panel = node("section",undefined,"panel");
  panel.append(node("h2","Version history"));
  book.versions.forEach(({action:a,decision,digest},i) => {
    const line = node("div",undefined,"line");
    line.append(node("p","v"+(i+1)+" · "+a.op+" · "+decision+" · "+digest.slice(0,12),"hint"));
    if (allowActions && i < book.versions.length - 1) {
      line.append(button("View v"+(i+1), () => {
        if (!mayLeave()) return;
        request({op:"version",book,version:i+1},earlier => {
          remember();
          display(earlier);
          showResult();
        });
      }));
    }
    panel.append(line);
    if (a.changes) for (const c of a.changes) panel.append(node("p",c.path+" → "+value(c.value)));
  });
  panel.append(node("p","Each version is recomputed on open. Checksums detect accidental changes. They do not prove authorship.","hint"));
  return panel;
}

function download(content, type, suffix) {
  const a = node("a");
  a.href = URL.createObjectURL(new Blob([content],{type}));
  a.download = "decision-" + lane + "-v" + book.versions.length + "-" + book.versions.at(-1).digest.slice(0,8) + suffix;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href),2000);
}

function downloadReport() {
  const doc = document.implementation.createHTMLDocument("Decision cases · " + lanes[lane][0]);
  const style = doc.createElement("style");
  style.textContent = "body{font:16px/1.5 system-ui;color:#17334b;margin:2rem;overflow-wrap:anywhere} " +
    "table{border-collapse:collapse;font-size:.9rem} th,td{text-align:left;border:1px solid #abc;padding:.4rem} " +
    ".metrics{display:flex;flex-wrap:wrap;gap:1rem} dt{color:#456} dd{margin:0;font-weight:bold} " +
    "pre{white-space:pre-wrap} th,td{overflow-wrap:normal} .scroll{overflow:auto} .eyebrow{color:#006d66} summary{font-weight:bold;margin:1rem 0}";
  const charset = doc.createElement("meta");
  charset.setAttribute("charset","utf-8");
  doc.documentElement.lang = "en";
  const viewport = doc.createElement("meta");
  viewport.name = "viewport";
  viewport.content = "width=device-width, initial-scale=1";
  doc.head.prepend(charset,viewport);
  doc.head.append(style);
  doc.body.append(node("h1",doc.title),node("p","Fictional exercise · Static report · Reopen the separate JSON worksheet to edit."),
    ...worksheetContent(),historyPanel(false),node("h2","Recorded facts"),node("pre",JSON.stringify(book.facts,null,2)));
  for (const el of doc.querySelectorAll("details")) el.open = true;
  download("<!doctype html>" + doc.documentElement.outerHTML,"text/html;charset=utf-8",".html");
}

function renderReport() {
  const report = $("report");
  report.replaceChildren();
  if (!book) {
    const preview = node("section",undefined,"panel");
    preview.append(node("div","Draft · "+lanes[lane][0],"eyebrow"));
    if (lane === "E") {
      preview.append(node("h2","What was known at entry?"),
        node("p","Check the completed bar, any required locate and each cited value. The engine rejects later evidence and citations that do not match."),
        node("h3","After you freeze"),
        node("p","Test a different trade or later observation. Then add the closing quantity, price and costs to review the outcome separately."));
    } else preview.append(node("h2","Set up a new comparison"),node("p","Edit the rows and IDs, then calculate. This creates a separate version history."));
    report.append(preview);
    return;
  }
  const panels = worksheetContent();
  const actions = node("div",undefined,"controls");
  const worksheet = button("Download worksheet",() => download(JSON.stringify(book),"application/json",".json"),"primary");
  const html = button("Download report",downloadReport);
  worksheet.dataset.download = html.dataset.download = "";
  actions.append(worksheet,html);
  panels[0].append(actions,node("p","Edit the JSON worksheet here using Open worksheet. The HTML report is for reading.","hint"));
  report.append(...panels,historyPanel(true));
}
function remember() {
  if (book) previous.push(book);
  if (previous.length > 12) previous.shift();
}

function restore() {
  if (mayLeave() && previous.length) {
    display(previous.pop());
    showResult();
  }
}

function display(saved, facts, kind=lane, label="") {
  lane = saved ? saved.lane : kind;
  preset = label;
  book = saved;
  draft = clone(book ? book.facts : facts);
  mode = book ? (lane === "E" ? "locked" : "edit") : "start";
  dirty = false;
  notify();
  $("banner").hidden = true;
  $("title").textContent = lanes[lane][1];
  $("purpose").textContent = lanes[lane][2];
  for (const tab of $("lanes").children) tab.setAttribute("aria-current", String(tab.dataset.lane === lane));
  const selector = $("examples");
  selector.replaceChildren();
  if (!preset) {
    const current = new Option("Current worksheet","");
    current.disabled = true;
    selector.add(current);
  }
  for (const name of Object.keys(examples[lane])) selector.add(new Option(name,name));
  selector.value = preset;
  renderFields();
  renderReport();
}

function mayLeave() {
  return !dirty || confirm("Discard the unsaved input changes?");
}

function choose(kind, label=Object.keys(examples[kind])[0]) {
  if (!mayLeave()) {
    $("examples").value = preset;
    return;
  }
  const facts = examples[kind][label];
  if (kind === "E") {
    remember();
    display(null,facts,kind,label);
  } else {
    request({op:"start",lane:kind,facts},saved => {
      remember();
      display(saved,null,kind,label);
    });
  }
}

async function load() {
  examples = await fetch("/examples.json").then(r => r.json());
  for (const [id,[name]] of Object.entries(lanes)) {
    const tab = button(name,() => choose(id));
    tab.dataset.lane = id;
    $("lanes").append(tab);
  }
  $("examples").addEventListener("change",e => choose(lane,e.target.value));
  $("copy").addEventListener("click",() => {
    if (!validFields()) return;
    const basis = mode === "start" || mode === "edit" ? draft : book.facts;
    if (mode !== "start" && mode !== "edit" && !mayLeave()) return;
    remember();
    display(null,basis);
  });
  $("open").addEventListener("click",() => {
    if (!mayLeave()) return;
    $("file").value = "";
    $("file").click();
  });
  $("file").addEventListener("change",async e => {
    const file = e.target.files[0];
    if (!file) return;
    if (file.size > 512 * 1024) return notify("Worksheet exceeds 512 KiB.");
    try {
      const raw = await file.text();
      // Validate a single JSON document here. Send the original bytes as text for strict
      // duplicate-field, precision and replay checks by the local host.
      try { JSON.parse(raw); } catch { return notify("Choose a JSON worksheet downloaded from this app."); }
      await request('{"op":"reopen","book":' + raw + '}', saved => {
        remember();
        display(saved);
        showResult();
      });
    } catch (error) {
      notify(error.message);
    }
  });
  choose("B");
}

load().catch(() => notify("Examples unavailable. Verify that the local server is running."));
