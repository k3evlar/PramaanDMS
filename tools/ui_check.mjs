// Phase 26: open every live screen as each role in headless Chrome over HTTPS, with the enforced CSP.
// Called by tools/ui_check.py (which signs the demo accounts in and writes the session file). Node 22 or newer
// (the built-in WebSocket). No packages. Not a test framework: it measures and saves screenshots.
//
//   node tools/ui_check.mjs <plan.json> <out dir> <chrome path>
//
// For each role and each page, at 1280 px (laptop) and at 390 px (an emulated phone, not a real one), it reports:
//   - sideways scroll: the page is wider than the window (scrollWidth > innerWidth)
//   - CSP violations: "securitypolicyviolation" events, and browser log entries that mention the policy
//   - console errors that are not a network answer (a script error)
//   - whether the page showed its heading (it rendered) and a "Demo" notice (it must not)
import { spawn } from 'node:child_process';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { setTimeout as sleep } from 'node:timers/promises';
import path from 'node:path';

const [planPath, outDirArg, chrome] = process.argv.slice(2);
const outDir = path.resolve(outDirArg);
const plan = JSON.parse(readFileSync(planPath, 'utf-8'));
mkdirSync(outDir, { recursive: true });
const BASE = plan.base;
const PORT = 9333;

const proc = spawn(chrome, [
  '--headless=new', `--remote-debugging-port=${PORT}`, '--ignore-certificate-errors', '--no-first-run', '--disable-gpu',
  '--hide-scrollbars', `--user-data-dir=${path.resolve(outDir, '.chrome-profile')}`, 'about:blank',
], { stdio: 'ignore' });

async function target() {
  for (let i = 0; i < 60; i++) {
    try {
      // Chrome's own debugging port on this machine (loopback, never a network address).
      // nosemgrep: typescript.react.security.react-insecure-request.react-insecure-request
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json();
      const page = list.find((t) => t.type === 'page');
      if (page) return page.webSocketDebuggerUrl;
    } catch { /* not up yet */ }
    await sleep(500);
  }
  throw new Error('Chrome did not start');
}

const ws = new WebSocket(await target());
await new Promise((ok) => ws.addEventListener('open', ok));
let seq = 0;
const waiting = new Map();
const events = [];
ws.addEventListener('message', (m) => {
  const msg = JSON.parse(m.data);
  if (msg.id && waiting.has(msg.id)) {
    const { ok, fail } = waiting.get(msg.id);
    waiting.delete(msg.id);
    msg.error ? fail(new Error(JSON.stringify(msg.error))) : ok(msg.result);
  } else if (msg.method) events.push(msg);
});
const send = (method, params = {}) =>
  new Promise((ok, fail) => {
    const id = ++seq;
    waiting.set(id, { ok, fail });
    ws.send(JSON.stringify({ id, method, params }));
  });

await send('Page.enable');
await send('Runtime.enable');
await send('Log.enable');
await send('Network.enable');
await send('Page.addScriptToEvaluateOnNewDocument', {
  source: `window.__csp = [];
    document.addEventListener('securitypolicyviolation', (e) => window.__csp.push(e.violatedDirective + ' ' + e.blockedURI));
    try { localStorage.setItem('pramaan_session', JSON.stringify({ state: { signedIn: true, currentUser: ${JSON.stringify(plan.placeholder_user)} }, version: 2 })); } catch (e) {}`,
});

const results = [];
for (const role of plan.roles) {
  await send('Network.clearBrowserCookies');
  await send('Network.setCookie', { name: plan.cookie_name, value: role.cookie, url: `${BASE}/`, secure: true, httpOnly: true, path: '/' });
  for (const vp of [{ name: 'laptop', width: 1280, height: 800, mobile: false }, { name: 'phone', width: 390, height: 844, mobile: true }]) {
    await send('Emulation.setDeviceMetricsOverride', { width: vp.width, height: vp.height, deviceScaleFactor: vp.mobile ? 2 : 1, mobile: vp.mobile });
    for (const pg of role.pages) {
      events.length = 0;
      await send('Page.navigate', { url: `${BASE}${pg.path}` });
      await sleep(1500);
      // wait for the page to stop loading (no busy marker, a heading present), up to 15 s
      let state;
      for (let i = 0; i < 30; i++) {
        state = (await send('Runtime.evaluate', {
          returnByValue: true,
          expression: `(() => ({ busy: !!document.querySelector('[aria-busy="true"], [role="status"] .animate-spin'),
            h1: (document.querySelector('h1') || {}).textContent || '', path: location.pathname,
            sw: document.documentElement.scrollWidth, iw: window.innerWidth, bw: document.body.scrollWidth,
            csp: window.__csp || [], text: document.body.innerText, title: document.title }))()`,
        })).result.value;
        if (!state.busy && state.h1) break;
        await sleep(500);
      }
      await sleep(400);
      state = (await send('Runtime.evaluate', {
        returnByValue: true,
        expression: `(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth, bw: document.body.scrollWidth,
          csp: window.__csp || [], text: document.body.innerText, h1: (document.querySelector('h1') || {}).textContent || '', path: location.pathname }))()`,
      })).result.value;
      const logCsp = events.filter((e) => e.method === 'Log.entryAdded' && (e.params.entry.source === 'security' || /content security policy/i.test(e.params.entry.text))).length;
      const scriptErrors = events.filter((e) => e.method === 'Runtime.exceptionThrown').length;
      const networkErrors = events.filter((e) => e.method === 'Network.responseReceived' && e.params.response.status >= 400 && e.params.response.url.includes('/api/'))
        .map((e) => `${e.params.response.status} ${new URL(e.params.response.url).pathname}`);
      const row = {
        role: role.name, page: pg.path, viewport: vp.name, width: vp.width, landed: state.path, heading: state.h1.trim(),
        sideways_scroll: state.sw > state.iw || state.bw > state.iw, scroll_width: Math.max(state.sw, state.bw), window_width: state.iw,
        csp_violations: state.csp.length + logCsp, script_errors: scriptErrors, api_errors: networkErrors,
        shows_demo_notice: /demo data/i.test(state.text), signed_out: state.path === '/login',
      };
      results.push(row);
      if (pg.shot) {
        const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true });
        writeFileSync(path.join(outDir, `${role.name.toLowerCase()}-${pg.shot}-${vp.width}.png`), Buffer.from(shot.data, 'base64'));
      }
      console.log(`${role.name.padEnd(10)} ${vp.name.padEnd(6)} ${pg.path.slice(0, 44).padEnd(44)} h1="${row.heading.slice(0, 28)}" sideways=${row.sideways_scroll} csp=${row.csp_violations} script=${row.script_errors} api=${row.api_errors.length}`);
    }
  }
}
writeFileSync(path.join(outDir, 'ui_check.json'), JSON.stringify(results, null, 1));
ws.close();
proc.kill();
const bad = results.filter((r) => r.sideways_scroll || r.csp_violations || r.script_errors || r.shows_demo_notice || r.signed_out || !r.heading);
console.log(`pages checked: ${results.length}; with a problem: ${bad.length}`);
for (const b of bad) console.log('  PROBLEM', JSON.stringify(b));
process.exit(bad.length ? 1 : 0);
