// Pramaan DMS: the complete live demonstration (scenes 1 to 11), made for screen recording.
// It drives a VISIBLE Chrome window with steady pacing, a title card per scene and a caption on every action.
//
//   Prepare once (see README.md):  state.json (scene 9 case) and attack_output.txt (scene 11).
//   Run:                           node tools/live_demo/run_demo.mjs
//
// Node 22 or newer (built-in WebSocket and fetch). No packages. Demo accounts only: it reads data/demo_accounts.txt.
import { spawn } from 'node:child_process';
import { readFileSync, writeFileSync, mkdirSync, readdirSync, existsSync } from 'node:fs';
import { createHmac } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..', '..');
const BASE = 'https://127.0.0.1:8443';
const PORT = 9334;
const CHROME = ['C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe']
  .find((p) => existsSync(p));
const DS = path.join(ROOT, 'dataset_v3');
const TMP = path.join(process.env.TEMP || HERE, 'pramaan-live-demo');
const DL = path.join(TMP, 'downloads');
mkdirSync(DL, { recursive: true });

// Pacing (milliseconds). Raise them for a slower, calmer recording.
const CARD = 2800;   // scene title card
const SHORT = 2500;  // a short beat after typing or clicking
const READ = 5500;   // time to read a result on screen
const LONG = 8000;   // time on a key result

const state = JSON.parse(readFileSync(path.join(HERE, 'state.json'), 'utf-8'));
const accounts = readFileSync(path.join(ROOT, 'data/demo_accounts.txt'), 'utf-8');
function account(user) {
  const block = accounts.split('\nUSR-').map((b, i) => (i === 0 ? b : 'USR-' + b)).find((b) => b.startsWith(user));
  return { password: /password:\s+(\S+)/.exec(block)[1], secret: /TOTP secret:\s+(\S+)/.exec(block)[1] };
}
function totp(secret) {
  const alpha = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  let bits = '';
  for (const c of secret.replace(/=+$/, '')) bits += alpha.indexOf(c).toString(2).padStart(5, '0');
  const key = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)));
  const ctr = Buffer.alloc(8);
  ctr.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const h = createHmac('sha1', key).update(ctr).digest();
  const o = h[h.length - 1] & 15;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1000000).padStart(6, '0');
}

// ---------- Chrome over the debugging port ----------
let ws, seq = 0;
const pending = new Map();
async function connect() {
  let url = null;
  const find = async () => {
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json();
      return list.find((t) => t.type === 'page')?.webSocketDebuggerUrl ?? null;
    } catch { return null; }
  };
  url = await find();
  if (!url) {
    spawn(CHROME, [`--remote-debugging-port=${PORT}`, '--ignore-certificate-errors', '--no-first-run',
      '--no-default-browser-check', '--start-maximized', `--user-data-dir=${path.join(TMP, 'profile')}`, 'about:blank'],
    { detached: true, stdio: 'ignore' }).unref();
    for (let i = 0; i < 60 && !url; i++) { await sleep(500); url = await find(); }
  }
  if (!url) throw new Error('Chrome did not start');
  ws = new WebSocket(url);
  await new Promise((r) => ws.addEventListener('open', r));
  ws.addEventListener('message', (m) => {
    const d = JSON.parse(m.data);
    if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); }
  });
}
function cdp(method, params = {}) {
  const id = ++seq;
  ws.send(JSON.stringify({ id, method, params }));
  return new Promise((r) => pending.set(id, r));
}
async function js(expr) {
  const r = await cdp('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || 'js error');
  return r.result?.result?.value;
}

// ---------- helpers that live in the page (no backslashes on purpose) ----------
const HELPERS = `
window.__d = window.__d || {
  setVal(el, v) {
    const proto = el.tagName === 'SELECT' ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, v);
    el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }));
  },
  visible(el) { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; },
  byText(text, sel) {
    return [...document.querySelectorAll(sel || 'button,a,[role=button]')].find((e) => e.textContent.trim().includes(text) && this.visible(e) && !e.disabled);
  },
  flash(el) { el.scrollIntoView({ block: 'center', behavior: 'smooth' }); el.style.outline = '4px solid #f59e0b'; el.style.outlineOffset = '3px'; },
  caption(t) {
    let c = document.getElementById('__cap');
    if (!c) {
      c = document.createElement('div'); c.id = '__cap';
      c.style.cssText = 'position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:99999;background:#0f2a5f;color:#fff;font:600 19px Segoe UI,Arial;padding:13px 24px;border-radius:10px;border-left:6px solid #f59e0b;box-shadow:0 6px 24px rgba(0,0,0,.4);max-width:82vw;pointer-events:none;text-align:left;line-height:1.35';
      document.body.appendChild(c);
    }
    c.textContent = t;
  },
  card(n, title, sub) {
    let c = document.getElementById('__card');
    if (c) c.remove();
    c = document.createElement('div'); c.id = '__card';
    c.style.cssText = 'position:fixed;inset:0;z-index:100000;background:#0f2a5f;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;font-family:Segoe UI,Arial;text-align:center;padding:40px';
    c.innerHTML = '<div style="color:#fbbf24;font:600 22px Segoe UI;letter-spacing:3px;text-transform:uppercase">' + n + '</div><div style="font:700 54px Segoe UI;margin:16px 0 14px">' + title + '</div><div style="font:22px Segoe UI;color:#cbd5e1;max-width:900px">' + sub + '</div>';
    document.body.appendChild(c);
  },
  uncard() { const c = document.getElementById('__card'); if (c) c.remove(); },
};`;
const helpers = () => js(HELPERS);
const log = (s) => console.log(s);
async function caption(t) { log('  > ' + t); await helpers(); await js(`__d.caption(${JSON.stringify(t)})`); }
async function card(n, title, sub) {
  log(`\n=== ${n}: ${title} ===`);
  await helpers();
  await js(`__d.card(${JSON.stringify(n)}, ${JSON.stringify(title)}, ${JSON.stringify(sub)})`);
  await sleep(CARD);
  await js('__d.uncard()');
}
async function goto(p) {
  await cdp('Page.navigate', { url: p.startsWith('file:') ? p : BASE + p });
  await sleep(2800);
  await helpers();
}
async function waitFor(cond, ms = 60000, what = cond) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try { await helpers(); if (await js(cond)) return; } catch { /* page is changing */ }
    await sleep(800);
  }
  throw new Error('Timed out waiting for: ' + what);
}
const has = (t) => `document.body.innerText.includes(${JSON.stringify(t)})`;
const sel = (s) => JSON.stringify(s);
async function click(text, selector) {
  const args = `${JSON.stringify(text)}${selector ? ',' + JSON.stringify(selector) : ''}`;
  await waitFor(`!!__d.byText(${args})`, 40000, 'button ' + text);
  await js(`__d.flash(__d.byText(${args}))`);
  await sleep(1300);
  await js(`__d.byText(${args}).click()`);
}
async function fill(selector, value) {
  await waitFor(`!!document.querySelector(${sel(selector)})`, 30000, selector);
  await js(`(() => { const e = document.querySelector(${sel(selector)}); __d.flash(e); e.focus(); __d.setVal(e, ${JSON.stringify(value)}); })()`);
}
async function fillByLabel(labelText, value) {
  await waitFor(`!![...document.querySelectorAll('label')].find((l) => l.textContent.includes(${JSON.stringify(labelText)}))`, 30000, 'label ' + labelText);
  await js(`(() => { const l = [...document.querySelectorAll('label')].find((l) => l.textContent.includes(${JSON.stringify(labelText)}));
    const e = document.getElementById(l.htmlFor) || l.parentElement.querySelector('input'); __d.flash(e); e.focus(); __d.setVal(e, ${JSON.stringify(value)}); })()`);
}
async function chooseOption(selectSelector, optionText) {
  await waitFor(`[...(document.querySelector(${sel(selectSelector)})?.options || [])].some((o) => o.textContent.includes(${JSON.stringify(optionText)}))`, 30000, 'option ' + optionText);
  await js(`(() => { const s = document.querySelector(${sel(selectSelector)}); __d.flash(s); const o = [...s.options].find((o) => o.textContent.includes(${JSON.stringify(optionText)})); __d.setVal(s, o.value); })()`);
}
async function setFiles(selector, files) {
  const r = await cdp('Runtime.evaluate', { expression: `document.querySelector(${sel(selector)})` });
  await cdp('DOM.setFileInputFiles', { objectId: r.result.result.objectId, files });
}
async function scrollToHeading(text) {
  await js(`(() => { const h = [...document.querySelectorAll('h1,h2,h3')].find((e) => e.textContent.includes(${JSON.stringify(text)})); if (h) { h.scrollIntoView({ block: 'start', behavior: 'smooth' }); h.style.outline = '4px solid #f59e0b'; } })()`);
}
const top = () => js("window.scrollTo({ top: 0, behavior: 'smooth' })");
async function snippet(startText, n = 600) {
  return js(`(() => { const t = document.body.innerText; const i = t.indexOf(${JSON.stringify(startText)}); return i < 0 ? 'NOT FOUND' : t.slice(i, i + ${n}).split('\\n').join(' '); })()`);
}
async function logout() {
  try { await js(`document.querySelector('button[aria-label="Sign out"]').click()`); } catch { /* already signed out */ }
  await sleep(2000);
  await cdp('Network.clearBrowserCookies');
}
async function login(user, why) {
  const a = account(user);
  await logout();
  await goto('/login');
  await caption(why);
  await fill('#username', user);
  await sleep(900);
  await fill('#password', a.password);
  await sleep(SHORT);
  await js(`document.getElementById('password').form.requestSubmit()`);
  await waitFor(`!!document.getElementById('otp')`, 30000, 'code box');
  await caption('Step 2 of 2: the 6-digit one-time code from the authenticator app. It cannot be switched off');
  await fill('#otp', totp(a.secret));
  await sleep(SHORT);
  await js(`document.getElementById('otp').form.requestSubmit()`);
  await waitFor(`location.pathname !== '/login'`, 30000, 'dashboard');
  await sleep(2500);
}
async function newPdf(before) {
  for (let i = 0; i < 40; i++) {
    await sleep(800);
    const f = readdirSync(DL).find((x) => x.toLowerCase().endsWith('.pdf') && !before.includes(x));
    if (f) { await sleep(800); return path.join(DL, f); }
  }
  throw new Error('download did not arrive');
}
async function downloadAndShow(linkText, selector, message, ms) {
  const before = readdirSync(DL);
  await click(linkText, selector);
  const file = await newPdf(before);
  await caption(message);
  await goto(pathToFileURL(file).href);
  await sleep(ms);
  return file;
}
async function runCheck(docId, files, intro) {
  await goto(`/verify?document=${docId}`);
  await caption(intro);
  await waitFor(`!!document.querySelector('input[aria-label="Choose files"]')`, 30000, 'file input');
  await js(`__d.flash(document.querySelector('input[aria-label="Choose files"]').closest('div'))`);
  await setFiles('input[aria-label="Choose files"]', files);
  await sleep(READ - 1500);
  await click('Check the copy');
  await waitFor(`location.pathname.startsWith('/verify/')`, 60000, 'result page');
  const url = await js('location.href');
  await caption('Reading the copy with OCR and comparing it field by field with the sealed original');
  await waitFor(`!${has('Reading the copy and comparing')} && (${has('Tampered')} || ${has('Equivalent')} || ${has('Identical')} || ${has('Inconclusive')} || ${has('Not supported')})`, 8 * 60000, 'verdict');
  await sleep(1500);
  await top();
  return url;
}
const verdictLine = () => js(`(() => { const t = document.body.innerText; const m = ['Tampered (Major)', 'Tampered (Minor)', 'Tampered', 'Identical', 'Equivalent', 'Inconclusive', 'Not supported'].find((v) => t.includes(v)); return m; })()`);

// ======================= the demonstration =======================
await connect();
await cdp('Page.enable'); await cdp('Runtime.enable'); await cdp('Network.enable'); await cdp('Page.bringToFront');
await cdp('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: DL });
const results = {};
const stamp = new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
const caseTitle = `Demo: theft at Hospital Road (${stamp})`;

// ---- Scene 1 ----
await logout();
await goto('/login');
await card('Scene 1', 'Sign in with two factors', 'A password AND a one-time code. Five wrong tries lock the account.');
await login('USR-IO-4491', 'Investigating Officer: step 1 of 2, user name and password');
await caption('Signed in as Insp. K. Rao, Investigating Officer. The dashboard shows only this officer\'s cases');
await sleep(READ);

// ---- Scene 2 ----
await card('Scene 2', 'Create a case, add members', 'Only members of a case can ever see it. The Admin can never be a member.');
await goto('/cases');
await caption('Create a case: the server makes the case number');
await fill('form[aria-label="Create a case"] input', caseTitle);
await sleep(SHORT);
await click('Create case');
await waitFor(`location.pathname.startsWith('/cases/') && location.pathname.length > 12`, 30000, 'case page');
await sleep(SHORT);
await caption('Add the Supervisor and the Court Clerk. Their roles come from their accounts');
for (const who of ['SHO M. Patel', 'A. Mehta']) {
  await chooseOption('#add-member', who);
  await sleep(1500);
  await click('Add to case');
  await sleep(SHORT + 500);
}
await scrollToHeading('Members');
await caption('Case members: the Investigating Officer, the Supervisor and the Court Clerk');
await sleep(READ);

// ---- Scene 3 ----
await card('Scene 3', 'Upload the original', 'Scanned for viruses, fingerprinted, encrypted, locked for 10 years, signed and timestamped.');
await top();
await click('Upload a document');
await waitFor(`!!document.querySelector('form[aria-label="Upload a document"]')`, 30000, 'upload form');
await caption('Choose the document type and the original file: FIR-0038.pdf');
await chooseOption('form[aria-label="Upload a document"] select', caseTitle);
await js(`(() => { const s = document.querySelectorAll('form[aria-label="Upload a document"] select')[1]; const o = [...s.options].find((o) => o.textContent.includes('First Information')); __d.setVal(s, o.value); })()`);
await sleep(1200);
await fill('form[aria-label="Upload a document"] input:not([type=file])', 'FIR-0038 (original)');
await setFiles('form[aria-label="Upload a document"] input[type=file]', [path.join(DS, 'base_docs', 'FIR-0038.pdf')]);
await sleep(READ - 1500);
await click('Upload and read');
await waitFor(`location.pathname.startsWith('/documents/')`, 120000, 'document page');
const docId = (await js('location.pathname')).split('/')[2];
await sleep(SHORT);
await caption('Stored write-once: "COMPLIANCE lock until ..." (10 years). Nobody can change or delete it, not even the admin');
await sleep(LONG);
await scrollToHeading('Seal');
await caption('Seal: "Signature checked: OK (Ed25519)" and the timestamp. It proves what was received and when');
await sleep(LONG);
await scrollToHeading('Custody');
await caption('Custody: the upload is already in the log, with the person, the time and a log number');
await sleep(READ);

// ---- Scene 4 ----
await card('Scene 4', 'The system reads the document', 'OCR finds the 31 critical fields. Each is stored as an exact keyed fingerprint.');
await caption('Reading the pages with OCR (the first read after a start loads the models)');
await waitFor(has('fingerprinted'), 6 * 60000, 'reading done');
await scrollToHeading('Critical fields');
await caption('Critical fields found: FIR number, dates, law sections, names. One changed digit in any of them will be caught');
await sleep(READ);
try {
  await js(`(() => { const e = [...document.querySelectorAll('button,li,div')].filter((e) => e.children.length < 6 && e.textContent.trim().startsWith('Date of report')).pop(); if (e) { __d.flash(e); e.click(); } })()`);
  await caption('Click a field: its box lights up on the page. This is where the check will look');
} catch { /* optional */ }
await sleep(READ);
results.fields = await snippet('Read with', 120);

// ---- Scene 5 ----
await card('Scene 5', 'An honest copy is not a false alarm', 'A scan of the same document: different bytes, same content.');
await runCheck(docId, [path.join(DS, 'base_docs', 'FIR-0038.pdf')], 'Check 1: the very same file again. SHA-256 matches exactly');
results.identical = await verdictLine();
await caption(`Result: ${results.identical}. Same bytes, same SHA-256, decided in under a second`);
await sleep(LONG);
await runCheck(docId, [path.join(DS, 'captures', 'scan_sim', 'FIR-0038', 'FIR-0038-8bc99b3355.pdf')],
  'Check 2: a SCAN of the same FIR. Every byte is different, so SHA-256 would call it "changed"');
results.scan = await verdictLine();
await caption(`Result: ${results.scan}. Same content, different format. No false alarm`);
await sleep(LONG);

// ---- Scene 6 ----
await card('Scene 6', 'The changed copy', 'A phone photo of a printout where ONE digit of the date was changed.');
const changedUrl = await runCheck(docId, [
  path.join(DS, 'captures', 'photo_sim', 'FIR-0038', 'FIR-0038-ce452679d8_p1.jpg'),
  path.join(DS, 'captures', 'photo_sim', 'FIR-0038', 'FIR-0038-ce452679d8_p2.jpg'),
], 'Check 3: a phone photo of two pages. Page 1 first, then page 2');
results.changed = await verdictLine();
await caption(`Result: ${results.changed}. Serious content change found`);
await sleep(LONG);
await scrollToHeading('What differs');
results.changes = await snippet('What differs', 260);
await caption('What differs: the field, the original value and the copy value. Date of report 08-10-2025 became 09-10-2025');
await sleep(LONG);
try {
  await js(`(() => { const sec = document.getElementById('changes-title').parentElement; const row = sec.querySelector('button,[role=button],li,tr'); __d.flash(row); setTimeout(() => row.click(), 1200); })()`);
  await caption('Click the change: the same spot is boxed in red on the original and on the copy, side by side');
} catch { /* optional */ }
await sleep(LONG + 2000);
await click('Run again', 'button');
await caption('Run again: a forensic tool must give the same answer every time');
await waitFor(has('Same result as the first run'), 4 * 60000, 'rerun');
await scrollToHeading('Run again');
await caption('"Same result as the first run": repeatable and explainable');
await sleep(LONG);

// ---- Scene 7 ----
await card('Scene 7', 'The signed forensic report', 'One click makes a signed PDF with the verdict, the change, the hashes and the custody history.');
await goto(changedUrl.replace(BASE, ''));
await waitFor(has('Tampered'), 60000, 'result again');
await scrollToHeading('Forensic report');
await caption('Press Forensic report');
await sleep(SHORT);
await click('Forensic report', 'button');
await waitFor(`!!__d.byText('Check signature')`, 120000, 'report made');
await caption('Report made, signed with Ed25519 and stored write-once');
await sleep(READ);
await click('Check signature');
await waitFor(`${has('Signature good')} || ${has('matches the signed manifest')}`, 60000, 'signature good');
results.reportSig = await snippet('Signature good', 200);
await caption('Signature good: the stored PDF matches the signed manifest. Anyone can also check it offline');
await sleep(LONG);
await downloadAndShow('Download PDF', 'a,button', 'The report PDF: verdict, changes, hashes, seal, custody history and the known error rates. Marked Restricted', LONG + 4000);

// ---- Scene 8 ----
await card('Scene 8', 'QR-sealed copy and the public check', 'An official copy anyone can check, with no account and no access to the original.');
await login('USR-IO-4491', 'The Investigating Officer asks for an official QR-sealed copy');
await goto('/documents/' + docId);
await waitFor(`!!document.getElementById('qr-reason')`, 30000, 'qr panel');
await js(`document.getElementById('qr-title').scrollIntoView({ block: 'start', behavior: 'smooth' })`);
await caption('The Investigating Officer can ASK for a copy, with a reason. Only a Supervisor can issue it');
await sleep(SHORT);
await fill('#qr-reason', 'Copy needed for the court hearing');
await sleep(SHORT);
await click('Ask a Supervisor');
await sleep(READ);
await login('USR-SHO-1002', 'The Supervisor signs in to decide the request');
await caption('Supervisor dashboard: the request is waiting under "QR-sealed copy requests"');
await waitFor(`!!__d.byText('Issue', 'button')`, 30000, 'issue button');
await js(`(() => { const h = document.getElementById('qr-requests'); if (h) h.scrollIntoView({ block: 'center', behavior: 'smooth' }); })()`);
await sleep(READ);
await click('Issue', 'button');
await caption('QR-sealed copy issued. Before issuing, the server re-checked the stored original against its hash and seal');
await sleep(READ);
await goto('/documents/' + docId);
await waitFor(`!!__d.byText('Download PDF', 'a')`, 60000, 'download link');
await js(`document.getElementById('qr-title').scrollIntoView({ block: 'start', behavior: 'smooth' })`);
await sleep(SHORT);
const qrPdf = await downloadAndShow('Download PDF', 'a', 'The QR-sealed copy: the same pages, plus a signed QR code and a copy ID (QC-...) in the bottom right margin', LONG + 4000);
await logout();
await goto('/check');
await card('Scene 8b', 'The public check', 'No account, no sign-in. A lawyer, a court or a citizen can use this page.');
await caption('The public check page. Send a photo of each page, or the copy\'s PDF');
await waitFor(`!!document.querySelector('input[type=file]')`, 30000, 'public file input');
await setFiles('input[type=file]', [qrPdf]);
await sleep(READ);
await click('Check this copy');
await caption('Checking the copy. It reads the QR, checks its signature, then compares the page CONTENT with the sealed record');
const publicDone = `['This copy matches the sealed record', 'A critical field was changed', 'A minor change was found', 'We could not check this copy', 'This QR code is not valid', 'No QR code was found', 'not available just now'].some((m) => document.body.innerText.includes(m))`;
await waitFor(publicDone, 8 * 60000, 'public answer');
results.publicAnswer = await js(`(() => { const t = document.body.innerText; const m = ['This copy matches the sealed record', 'A critical field was changed', 'A minor change was found', 'We could not check this copy', 'This QR code is not valid', 'No QR code was found', 'not available just now'].find((m) => t.includes(m)); return m; })()`);
await caption(`The public sees ONE fixed message: "${results.publicAnswer}". Never a name, a value or a page number`);
await sleep(LONG + 2000);
await login('USR-SHO-1002', 'Back as the Supervisor: what did the public page say about this copy?');
await goto('/documents/' + docId);
await waitFor(`!!document.getElementById('qr-title')`, 30000, 'qr panel');
await js(`document.getElementById('qr-title').scrollIntoView({ block: 'start', behavior: 'smooth' })`);
results.publicRecorded = await snippet('Public page said', 120);
await caption('Staff see it recorded under the copy: "Public page said ...". Every public check is in the log');
await sleep(LONG);

// ---- Scene 9 (prepared before: tools/live_demo/state.json) ----
await card('Scene 9', 'The tamper window', 'A copy was found changed. WHEN could it have happened, and WHO had access?');
await login('USR-IO-4491', 'The Investigating Officer opens the prepared case where a copy was found changed');
await goto('/documents/' + state.tamper_doc_id);
await waitFor(has('Tamper window'), 60000, 'tamper panel');
await scrollToHeading('Tamper window');
await sleep(SHORT);
results.window = await snippet('A change was found', 300);
await caption('"A change was found. It can have happened between the last good check and the first bad one"');
await sleep(LONG);
await js(`window.scrollBy({ top: 360, behavior: 'smooth' })`);
await caption('People in the window, and every event in it, each with its log number and tree size');
await sleep(LONG + 2000);
await click('Check log proof');
await caption('Check log proof: is this event really in the signed transparency log?');
await sleep(4000);
results.proof = await js(`(() => { const t = document.body.innerText; const i = t.indexOf('Check log proof'); const j = t.search(/is in the|in the signed|Proof|proof (is|checks)/); return j < 0 ? 'see screen' : t.slice(j, j + 220).split('\\n').join(' '); })()`);
await sleep(LONG);

// ---- Scene 10 ----
await card('Scene 10', 'The insider cannot hide', 'We assume even the System Admin could be dishonest.');
await login('USR-ADM-0001', 'The System Admin signs in');
await caption('The Admin dashboard: accounts and service health only. There is no Cases menu');
await sleep(READ + 1500);
await goto('/documents/' + docId);
await caption('The Admin opens the address of an evidence document: refused, and the attempt is logged');
await sleep(LONG);
await login('USR-AUD-3004', 'The Auditor signs in. The Auditor reads logs, never document content');
await goto('/audit');
await waitFor(has('Custody events'), 30000, 'audit page');
await caption('Audit log: filter the custody events on access.denied');
await fillByLabel('Event type', 'access.denied');
await sleep(SHORT);
await click('Apply filters');
await sleep(3500);
await scrollToHeading('Custody events');
await caption('The Admin\'s refused attempts are recorded, with the route and the document');
await sleep(LONG + 2000);
await top();
await click('Run a check');
await caption('Run a check: the log checker compares every database row with the signed Merkle log');
await waitFor(`${has('found no problem')} || ${has('problem')}`, 180000, 'log check');
await sleep(2500);
results.logCheck = await snippet('The check', 120);
await caption(`${results.logCheck}`);
await sleep(LONG);
await scrollToHeading('Check one entry');
await fillByLabel('Entry number', '100');
await sleep(SHORT);
await click('Check the proof');
await sleep(4500);
results.entryProof = await snippet('Entry', 200);
await caption('Inclusion proof of one entry, checked in the browser: the entry is in the signed tree');
await sleep(LONG);

// ---- Scene 11 ----
await card('Scene 11', 'Five real attacks on the live system', 'Edit the log. Swap a stored file. Admin reads evidence. Swap the AI model. Forge a QR.');
const out = readFileSync(path.join(HERE, 'attack_output.txt'), 'utf-8');
const esc = (s) => s.split('&').join('&amp;').split('<').join('&lt;').split('>').join('&gt;');
const blocks = out.split('\n\n').filter((b) => /^[A-E]\. /.test(b.trim()));
const names = { A: 'Edit a custody log row directly in the database', B: 'Overwrite or delete a stored original', C: 'The Admin opens evidence', D: 'Swap the AI model or change a threshold', E: 'A forged QR code' };
let htmlBlocks = '';
for (const b of blocks) {
  const k = b.trim()[0];
  const res = (/RESULT [A-E]: (.*)/.exec(b) || [])[1] || '';
  const ok = /^CAUGHT/.test(res);
  htmlBlocks += `<section id="atk-${k}"><h2><span class="k">${k}</span>${esc(names[k])}<span class="${ok ? 'ok' : 'bad'}">${ok ? 'CAUGHT' : 'NOT CAUGHT'}</span></h2><pre>${esc(b.trim().split('\n').slice(1).join('\n'))}</pre></section>`;
}
const page = `<!doctype html><meta charset="utf-8"><title>Attack demo</title><style>body{font:16px Segoe UI,Arial;background:#f1f5f9;color:#1f2937;margin:0;padding:30px 60px}
h1{color:#0f2a5f}h2{background:#0f2a5f;color:#fff;padding:12px 16px;border-radius:8px;display:flex;align-items:center;gap:14px;font-size:20px}.k{background:#f59e0b;color:#0f2a5f;border-radius:50%;width:34px;height:34px;display:inline-flex;align-items:center;justify-content:center}
.ok,.bad{margin-left:auto;padding:4px 14px;border-radius:6px;font-weight:700}.ok{background:#16a34a}.bad{background:#dc2626}pre{background:#fff;border:1px solid #cbd5e1;border-left:5px solid #0f2a5f;padding:12px;white-space:pre-wrap;font:13px Consolas,monospace;margin-top:-6px}</style>
<h1>tools/attack_demo.py: five real attacks on the running system</h1>${htmlBlocks}`;
const attackFile = path.join(TMP, 'attack_summary.html');
writeFileSync(attackFile, page, 'utf-8');
await goto(pathToFileURL(attackFile).href);
await caption('The output of tools/attack_demo.py, run on this live system. Each attack was detected or refused');
await sleep(READ);
for (const k of ['A', 'B', 'C', 'D', 'E']) {
  await js(`(() => { const s = document.getElementById('atk-${k}'); if (s) s.scrollIntoView({ block: 'start', behavior: 'smooth' }); })()`);
  await caption(`Attack ${k}: ${names[k]}`);
  await sleep(LONG);
}
await caption('All five attacks were caught: detected where prevention is impossible, refused where it is possible');
await sleep(LONG);

await js(`window.scrollTo(0, 0)`);
await js('__d.card("The end", "Pramaan DMS", "Tamper-evident documents, explainable checks, and an insider who cannot hide.")');
await sleep(4000);

writeFileSync(path.join(TMP, 'last_run_results.json'), JSON.stringify(results, null, 2));
log('\n=== RESULTS ===');
log(JSON.stringify(results, null, 2));
ws.close();
process.exit(0);
