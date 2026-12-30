/**
 * End-to-end check of the offline-first web app, in headless Chrome over the
 * DevTools protocol (no test framework needed — Node 22+ has WebSocket).
 *
 * The browser reaches the stack through a small proxy of this script's own, so
 * the server can be made to go away without touching the stack.
 *
 * 1. Sign in with a new account and let the first sync download everything.
 * 2. Close the proxy — the server is now unreachable for real, not merely
 *    "offline" in DevTools.
 * 3. Reload: the service worker must start the app, IndexedDB must feed it.
 * 4. Play a whole practice session offline; it must land in the outbox. The
 *    garden and My progress (as the last sync saved it) must open too.
 * 5. Open the proxy again: the app must notice by itself, sync, empty the
 *    outbox, and the server must pay out for the session.
 *
 *   npm run check:pwa                          # needs a built web app and Google Chrome
 *   npm run check:pwa -- http://localhost:3000
 *
 * Not the development server: that one has no service worker.
 */
const { spawn } = require('node:child_process');
const http = require('node:http');
const path = require('node:path');

const CHROME = process.env.CHROME ?? 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const TARGET = new URL(process.argv[2] ?? 'http://localhost:3000');
const PORT = 9333;
const PROXY_PORT = 9334;
const BASE = `http://localhost:${PROXY_PORT}`;
// Short on purpose: a deep profile path breaks CacheStorage in headless Chrome.
const PROFILE = path.join(require('node:os').tmpdir(), `kc-${Date.now()}`);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let failures = 0;
const check = (ok, label) => {
  if (!ok) failures += 1;
  console.log(`  ${ok ? 'ok  ' : 'FAIL'}  ${label}`);
};

let proxy;
let browser;
function serverUp() {
  proxy = http.createServer((req, res) => {
    const passed = http.request(
      { hostname: TARGET.hostname, port: TARGET.port || 80, path: req.url, method: req.method, headers: req.headers },
      (answer) => {
        res.writeHead(answer.statusCode, answer.headers);
        answer.pipe(res);
      },
    );
    passed.on('error', () => res.destroy());
    req.pipe(passed);
  });
  return new Promise((done, failed) => proxy.once('error', failed).listen(PROXY_PORT, 'localhost', done));
}
function serverDown() {
  const closed = new Promise((done) => proxy.close(done));
  proxy.closeAllConnections();
  return closed;
}

async function main() {
  await serverUp();
  browser = spawn(CHROME, [
    '--headless=new',
    `--remote-debugging-port=${PORT}`,
    `--user-data-dir=${PROFILE}`,
    '--no-first-run',
    '--window-size=1280,900',
    '--lang=en-US',
    '--accept-lang=en-US',
    'about:blank',
  ]);
  let targets;
  for (let i = 0; i < 200; i += 1) {
    try {
      targets = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json();
      if (targets.some((t) => t.type === 'page')) break;
    } catch {}
    await sleep(200);
  }
  const page = targets?.find((t) => t.type === 'page');
  if (!page) throw new Error('Chrome did not start: ' + CHROME);
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((r) => ws.addEventListener('open', r));
  let id = 0;
  const waiting = new Map();
  const logs = [];
  ws.addEventListener('message', (event) => {
    const msg = JSON.parse(event.data);
    if (msg.id && waiting.has(msg.id)) {
      waiting.get(msg.id)(msg);
      waiting.delete(msg.id);
    } else if (msg.method === 'ServiceWorker.workerErrorReported') {
      logs.push('service worker: ' + msg.params.errorMessage.errorMessage);
    } else if (msg.method === 'Runtime.exceptionThrown') {
      logs.push('EXCEPTION ' + (msg.params.exceptionDetails.exception?.description ?? msg.params.exceptionDetails.text));
    } else if (msg.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(msg.params.type)) {
      logs.push(`${msg.params.type}: ${msg.params.args.map((a) => a.value ?? a.description).join(' ')}`.slice(0, 300));
    }
  });
  const send = (method, params = {}) =>
    new Promise((resolve) => {
      id += 1;
      waiting.set(id, resolve);
      ws.send(JSON.stringify({ id, method, params }));
    });
  const evaluate = async (expression) => {
    const res = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
    if (res.result?.exceptionDetails) throw new Error(JSON.stringify(res.result.exceptionDetails).slice(0, 500));
    return res.result?.result?.value;
  };
  const text = () => evaluate('document.body.innerText');
  const go = async (hash) => {
    // A unique query string makes every call a real page load, not a hash change.
    await send('Page.navigate', { url: `${BASE}/?load=${Date.now()}${hash}` });
    await sleep(3500);
  };
  /** Click the smallest button whose text matches. */
  const click = async (pattern) => {
    const box = await evaluate(`(() => {
      const re = new RegExp(${JSON.stringify(pattern)});
      const all = [...document.querySelectorAll('[role="button"],[role="radio"],[role="checkbox"],button,[tabindex="0"]')]
        .filter((el) => re.test(el.innerText.trim()) && el.offsetParent !== null);
      all.sort((a, b) => a.innerText.length - b.innerText.length);
      const el = all[0];
      if (!el) return null;
      el.scrollIntoView({ block: 'center' });
      const r = el.getBoundingClientRect();
      return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
    })()`);
    if (!box) return false;
    for (const type of ['mousePressed', 'mouseReleased']) {
      await send('Input.dispatchMouseEvent', { type, x: box.x, y: box.y, button: 'left', clickCount: 1 });
    }
    await sleep(400);
    return true;
  };
  const idb = (userId) =>
    evaluate(`(async () => {
      const open = indexedDB.open('kantanji-u-${userId}');
      const db = await new Promise((res, rej) => { open.onsuccess = () => res(open.result); open.onerror = () => rej(open.error); });
      const all = (store) => new Promise((res) => { const r = db.transaction(store).objectStore(store).getAll(); r.onsuccess = () => res(r.result); });
      const cache = await all('cache');
      const outbox = await all('outbox');
      db.close();
      return { keys: cache.map((row) => row.key), bytes: cache.reduce((t, row) => t + row.bytes, 0), outbox: outbox.map((row) => row.op.kind), ops: outbox.map((row) => row.op) };
    })()`);

  await send('Page.enable');
  await send('Runtime.enable');
  await send('ServiceWorker.enable');

  console.log('--- online: sign in, first sync ---');
  await go('#/home');
  const { userId, deckCount, lessonKey } = await evaluate(`(async () => {
    const name = 'pwa_' + Math.random().toString(36).slice(2, 10);
    const r = await fetch('/api/v1/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: name, password: 'password123' }) });
    const b = await r.json();
    // A deck of its own, so that it does not matter what the library holds.
    const headers = { 'Content-Type': 'application/json', Authorization: 'Bearer ' + b.access_token };
    const entries = ['一', '二'].map((kanji, lesson) => ({
      kanji, onyomi: [], kunyomi: [], lesson: 'Lesson ' + (lesson + 1),
      vocab: ['', '日', '月', '年', '人', '本'].map((rest, at) => ({
        tango: kanji + rest + '<' + 'あいうえおかきくけこさし'[lesson * 6 + at] + '>', imi: 'meaning ' + (lesson * 6 + at),
      })),
    }));
    const made = await fetch('/api/v1/decks/import', { method: 'POST', headers,
      body: JSON.stringify({ slug: 'offline-check', title: 'Offline check', entries }) });
    if (!made.ok) throw new Error('deck: ' + await made.text());
    const { deck } = await made.json();
    const { lessons } = await (await fetch('/api/v1/decks/' + deck.id, { headers })).json();
    const { decks } = await (await fetch('/api/v1/decks', { headers })).json();
    localStorage.setItem('@kantanji/session', JSON.stringify({ token: b.access_token, user: b.user }));
    return { userId: b.user.id, deckCount: decks.length, lessonKey: lessons[0].key };
  })()`);
  await go('#/home');
  // Until everything is on the device: how long that takes depends on the library.
  for (let i = 0; i < 30; i += 1) {
    await sleep(1000);
    const { keys } = await idb(userId).catch(() => ({ keys: [] }));
    if (keys.filter((k) => k.startsWith('decks/detail/')).length >= deckCount && keys.filter((k) => k.startsWith('stats/me/')).length >= 5) break;
  }
  const controlled = await evaluate('Boolean(navigator.serviceWorker && navigator.serviceWorker.controller)');
  const swReady = await evaluate('navigator.serviceWorker.getRegistration().then((r) => Boolean(r && r.active))');
  check(swReady, 'the service worker is installed and active');
  const first = await idb(userId);
  check(first.keys.includes('decks/list'), `deck list cached (${first.keys.length} entries, ${Math.round(first.bytes / 1024)} KB)`);
  check(first.keys.filter((k) => k.startsWith('decks/detail/')).length === deckCount, `every deck downloaded: ${first.keys.filter((k) => k.startsWith('decks/detail/')).join(', ')}`);
  check(first.keys.includes('garden/state') && first.keys.includes('homework/assignments'), 'garden and homework cached');
  const progressViews = first.keys.filter((k) => k.startsWith('stats/me/') && k.endsWith('/*'));
  check(progressViews.length === 5, `My progress saved for every period: ${progressViews.join(', ')}`);
  const bambooBefore = await evaluate(`fetch('/api/v1/garden', { headers: { Authorization: 'Bearer ' + JSON.parse(localStorage.getItem('@kantanji/session')).token } }).then((r) => r.json()).then((g) => g.bamboo)`);
  console.log(`  (server bamboo before: ${bambooBefore}; page controlled by SW on first load: ${controlled})`);

  // KanjiBase's own UI lives under /db/ on the same origin. With Kantanji's
  // service worker installed, a visit there must still reach KanjiBase — the
  // worker's navigation fallback must not answer it with the Kantanji shell.
  await send('Page.navigate', { url: `${BASE}/db/` });
  await sleep(3500);
  const dbTitle = await evaluate('document.title');
  check(dbTitle === 'KanjiBase', `/db/ shows KanjiBase, not Kantanji (title: ${dbTitle})`);

  console.log('\n--- server down: cold start from the service worker ---');
  await serverDown();
  await go('#/decks');
  await sleep(2000);
  let body = await text();
  check(body.includes('KanTanJi'), 'the app starts with the server unreachable');
  check(/Offline/.test(body), 'the offline banner is shown');
  check(body.includes('Start practice'), 'the deck page renders from the device');

  console.log('\n--- practice offline ---');
  check(await click('^Offline check'), 'chose the deck');
  await sleep(1200);
  check(/Which lessons\?/.test(await text()), 'it offers its lessons, offline');
  check(await click('^Lesson 1'), 'chose lesson 1');
  check(await click('^Start practice$'), 'start practice');
  await sleep(1500);
  let answered = 0;
  for (let i = 0; i < 12; i += 1) {
    body = await text();
    if (/See results|Next question/.test(body) === false && !(await click('^A\\s'))) break;
    if (!/See results|Next question/.test(await text())) await click('^A\\s');
    answered += 1;
    if (await click('^See results$')) break;
    await click('^Next question$');
  }
  await sleep(800);
  body = await text();
  check(/Saved on this device/.test(body), `results say it is saved for later (${answered} answered)`);
  const queued = await idb(userId);
  // What was chosen on the page is handed in too.
  const played = queued.ops.filter((op) => op.kind === 'practice.finished');
  check(played.length === 1, `the session is in the outbox: [${queued.outbox}]`);
  const lessons = JSON.stringify(played[0]?.lesson_keys);
  check(lessons === JSON.stringify([lessonKey]), `the queued session records the lesson it practised (${lessons})`);

  await go('#/garden');
  body = await text();
  check(/bamboo|Bamboo|🎋/.test(body) && !/could not load/i.test(body), 'the garden opens offline');

  // The copy the first sync saved: the session just played is not in it yet.
  await go('#/stats');
  body = await text();
  check(/Offline: this is your progress as it was on/.test(body) && body.includes('Overview'), 'My progress opens offline, from the last sync');
  check(/1 practice session\(s\) on this device are still waiting to sync/.test(body), 'and says the queued session is not counted yet');

  console.log('\n--- server back: automatic recovery and sync ---');
  await serverUp();
  let drained = false;
  for (let i = 0; i < 25 && !drained; i += 1) {
    await sleep(2000);
    drained = (await idb(userId)).outbox.length === 0;
  }
  check(drained, 'the app noticed the server was back and emptied the outbox');
  const bambooAfter = await evaluate(`fetch('/api/v1/garden', { headers: { Authorization: 'Bearer ' + JSON.parse(localStorage.getItem('@kantanji/session')).token } }).then((r) => r.json()).then((g) => g.bamboo)`);
  // Exactly what the device previewed — not merely "more than before": the
  // test answers blindly, so a session can come to nothing (never less).
  const previewed = Number(played[0]?.local_bamboo ?? NaN);
  check(previewed >= 0, `the device queued a session total of zero or more (${previewed})`);
  check(
    bambooAfter === bambooBefore + previewed,
    `the server paid what the device previewed (${bambooBefore} -> ${bambooAfter}, previewed ${previewed >= 0 ? '+' : ''}${previewed})`,
  );

  // ------------------------------------------------- deleting an account --
  console.log('\n--- deleting an account, through Settings ---');
  const doomed = await evaluate(`(async () => {
    const name = 'pwa_' + Math.random().toString(36).slice(2, 10);
    const r = await fetch('/api/v1/auth/register', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: name, password: 'password123' }) });
    const b = await r.json();
    localStorage.setItem('@kantanji/session', JSON.stringify({ token: b.access_token, user: b.user }));
    return { id: b.user.id, token: b.access_token };
  })()`);
  await go('#/settings');
  await sleep(2500);
  check(await click('^Delete account$'), 'Settings offers account deletion');
  await sleep(600);
  check(/Delete your account\?/.test(await text()), 'it asks first, and says what will be lost');
  await evaluate(`document.querySelector('input[type="password"]').focus()`);
  await send('Input.insertText', { text: 'password123' });
  await sleep(300);
  check(await click('^Delete my account$'), 'confirmed with the password');
  await sleep(2500);
  const after = await evaluate(`(async () => ({
    session: localStorage.getItem('@kantanji/session'),
    me: (await fetch('/api/v1/auth/me', { headers: { Authorization: 'Bearer ${doomed.token}' } })).status,
    stores: (await indexedDB.databases()).map((db) => db.name),
  }))()`);
  check(after.session === null, 'signed out on the device');
  check(after.me === 401, `the account is gone on the server (/auth/me -> ${after.me})`);
  check(!after.stores.includes(`kantanji-u-${doomed.id}`), "the account's local store was deleted");

  if (logs.length) console.log('\nbrowser errors/warnings:\n  ' + [...new Set(logs)].slice(0, 12).join('\n  '));
  ws.close();
  browser.kill();
  console.log(failures ? `\n${failures} failure(s)` : '\nOK — offline-first web app works end to end');
  process.exit(failures ? 1 : 0);
}

main().catch((error) => {
  console.error(error);
  browser?.kill();
  process.exit(1);
});
