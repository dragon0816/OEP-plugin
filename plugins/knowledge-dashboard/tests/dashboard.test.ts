// Headless checks of the generated dashboard: build the synthetic sample with the local tool, then render every
// view of the static page in a Node VM (no browser) in both languages and inspect the HTML and JSON.
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';
import vm from 'node:vm';

const plugin = fileURLToPath(new URL('../', import.meta.url));
const repo = join(plugin, '..', '..');
const python = ['python', 'python3', 'py'].find((command) =>
  spawnSync(command, ['-c', 'import sys; assert sys.version_info >= (3, 12)'], { stdio: 'ignore' }).status === 0);
const skip = !python && 'Python 3.12 is not available';

type Data = Record<string, any>;
interface KD {
  renderView(data: Data, route: { view: string; id: string | null }, lang: string): string;
  parseRoute(hash: string): { view: string; id: string | null };
  mount(element: unknown, data: Data, env: unknown): { draw(): void; state: { lang: string } };
}

let site = '';
function build(): string {
  if (site) return site;
  mkdirSync(join(repo, '.tmp'), { recursive: true });
  site = mkdtempSync(join(repo, '.tmp', 'kd-dashboard-'));
  const result = spawnSync(python!, ['-B', join(plugin, 'tools', 'kd.py'), 'build',
    '--edition', join(plugin, 'samples', 'edition-2026-12.json'), '--previous', join(plugin, 'samples', 'edition-2026-11.json'),
    '--out', site, '--as-of', '2026-12-02T00:00:00Z'], { encoding: 'utf8', env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' } });
  assert.equal(result.status, 0, result.stderr + result.stdout);
  return site;
}

function load(dataOverride?: (data: Data) => void): { kd: KD; data: Data } {
  const root = build();
  const context: Record<string, any> = {};
  context.window = context;
  vm.createContext(context);
  vm.runInContext(readFileSync(join(root, 'data.js'), 'utf8'), context, { filename: 'data.js' });
  if (dataOverride) dataOverride(context.KD_DATA);
  vm.runInContext(readFileSync(join(root, 'app.js'), 'utf8'), context, { filename: 'app.js' });
  return { kd: context.KD as KD, data: context.KD_DATA as Data };
}

function clean(html: string, where: string) {
  for (const bad of ['undefined', 'NaN', '[object Object]', 'null</']) assert.ok(!html.includes(bad), `${where} contains ${bad}`);
}

test.after(() => { if (site) rmSync(site, { recursive: true, force: true }); });

test('the site is self-contained and works offline', { skip }, () => {
  const root = build();
  for (const file of ['index.html', 'app.css', 'app.js', 'data.js', '_headers', 'data/tree.json', 'data/companies.json',
    'data/products.json', 'data/gaps.json', 'data/changes.json', 'data/meta.json', 'data/report.json']) {
    assert.ok(existsSync(join(root, file)), `${file} is missing`);
  }
  const html = readFileSync(join(root, 'index.html'), 'utf8');
  const references = [...html.matchAll(/(?:src|href)="([^"]+)"/g)].map((match) => match[1]);
  assert.deepEqual(references, ['app.css', 'data.js', 'app.js']);
  assert.ok(html.indexOf('data.js') < html.indexOf('app.js'));
  for (const file of ['index.html', 'app.css', 'app.js']) {
    const text = readFileSync(join(root, file), 'utf8');
    assert.doesNotMatch(text, /https?:\/\/(?!example\.invalid)/, `${file} must not load anything from the network`);
    assert.doesNotMatch(text, /@import|url\(/, `${file} must not import remote styles or fonts`);
  }
  assert.match(readFileSync(join(root, '_headers'), 'utf8'), /Content-Security-Policy: default-src 'none'; script-src 'self'/);
});

test('the JSON outputs agree with each other', { skip }, () => {
  const root = build();
  const read = (name: string) => JSON.parse(readFileSync(join(root, 'data', name), 'utf8'));
  const meta = read('meta.json');
  const tree = read('tree.json');
  const companies = read('companies.json');
  const products = read('products.json');
  const gaps = read('gaps.json');
  assert.equal(Object.keys(tree.nodes).length, meta.counts.nodes);
  assert.equal(companies.order.length, meta.counts.companies);
  assert.equal(Object.keys(products.products).length, meta.counts.products);
  assert.equal(gaps.gaps.length, meta.counts.gaps);
  for (const node of Object.values<any>(tree.nodes)) {
    for (const child of node.children) assert.equal(tree.nodes[child].parent, node.id);
    for (const row of node.products) assert.ok(products.mappings[row.key], `mapping ${row.key} exists`);
  }
  for (const requirement of Object.values<any>(tree.requirements)) {
    for (const key of requirement.mappings) assert.ok(products.mappings[key]);
  }
});

test('every view renders in both languages', { skip }, () => {
  const { kd, data } = load();
  const routes: { view: string; id: string | null }[] = [{ view: 'map', id: null }, { view: 'companies', id: null },
    { view: 'products', id: null }, { view: 'gaps', id: null }, { view: 'changes', id: null }, { view: 'data', id: null }];
  for (const id of Object.keys(data.tree.nodes)) routes.push({ view: 'node', id });
  for (const id of data.companies.order) routes.push({ view: 'company', id });
  for (const id of Object.keys(data.products.products)) routes.push({ view: 'product', id });
  for (const id of Object.keys(data.tree.requirements)) routes.push({ view: 'requirement', id });
  for (const lang of ['en', 'zh-TW']) {
    for (const route of routes) clean(kd.renderView(data, route, lang), `${lang} ${route.view}/${route.id}`);
  }
  const node = kd.renderView(data, { view: 'node', id: 'comp-llc' }, 'en');
  assert.match(node, /Isolated LLC stage/);
  assert.match(node, /Double-pulse switching transient capture/);
  assert.match(node, /SX-2500 oscilloscope-like instrument/);
  assert.match(node, /Full match/);
  assert.match(node, /Spec comparison/);
  assert.match(node, /AI server 800 VDC power distribution<\/a>/, 'breadcrumb links back to the application');
  const zh = kd.renderView(data, { view: 'node', id: 'comp-llc' }, 'zh-TW');
  assert.match(zh, /隔離式 LLC 級/);
  assert.match(zh, /完全符合/);
  assert.match(zh, /規格比對/);
  const company = kd.renderView(data, { view: 'company', id: 'co-voltaris' }, 'en');
  assert.match(company, /Suggested product set/);
  assert.match(company, /HVD-2000/);
  assert.match(company, /Inferred/);
  const gaps = kd.renderView(data, { view: 'gaps', id: null }, 'zh-TW');
  assert.match(gaps, /故障電流切斷擷取/);
  assert.match(gaps, /只有部分符合/);
  const changes = kd.renderView(data, { view: 'changes', id: null }, 'en');
  assert.match(changes, /Gap closed: Drain-source voltage during switching/);
  assert.match(changes, /Nimbus Gate Devices at Isolated gate driver IC: Inferred → Confirmed/);
  const dataView = kd.renderView(data, { view: 'data', id: null }, 'en');
  assert.match(dataView, /stale-data/);
  assert.match(dataView, /href="https:\/\/example\.invalid\/datasheets\/sx-500"/);
  assert.match(kd.renderView(data, { view: 'node', id: 'missing' }, 'en'), /not in the current edition/);
});

test('rendering escapes card text and drops unsafe links', { skip }, () => {
  const { kd, data } = load((data) => {
    data.companies.companies['co-kestrel'].name = '<img src=x onerror=alert(1)>';
    data.companies.companies['co-kestrel'].website = 'javascript:alert(1)';
    data.tree.nodes['ps-sic-1200'].companies[0].source.url = 'javascript:alert(2)';
    data.tree.requirements['req-sic-dpt'].name = { en: '"><script>alert(3)</script>' };
  });
  for (const route of [{ view: 'company', id: 'co-kestrel' }, { view: 'node', id: 'ps-sic-1200' }, { view: 'node', id: 'comp-llc' },
    { view: 'data', id: null }, { view: 'companies', id: null }]) {
    const html = kd.renderView(data, route, 'en');
    assert.ok(!html.includes('<img'), `${route.view} renders raw HTML`);
    assert.ok(!html.includes('<script'), `${route.view} renders a script tag`);
    assert.ok(!/href="javascript:/i.test(html), `${route.view} links javascript:`);
  }
  assert.deepEqual({ ...kd.parseRoute('#node/%E0%A4%A') }, { view: 'node', id: null });
  assert.deepEqual({ ...kd.parseRoute('#nonsense') }, { view: 'map', id: null });
});

test('the page mounts, follows links and switches language', { skip }, () => {
  const { kd, data } = load();
  const handlers: Record<string, (event: unknown) => void> = {};
  const element = { innerHTML: '', addEventListener: (type: string, fn: (event: unknown) => void) => { handlers['el:' + type] = fn; } };
  const stored: Record<string, string> = {};
  const win = {
    location: { hash: '#company/co-kestrel' }, navigator: { language: 'en-US' },
    localStorage: { getItem: (key: string) => stored[key] ?? null, setItem: (key: string, value: string) => { stored[key] = value; } },
    addEventListener: (type: string, fn: (event: unknown) => void) => { handlers['win:' + type] = fn; }, scrollTo: () => {},
  };
  const doc = { documentElement: { lang: '' }, title: '' };
  const app = kd.mount(element, data, { window: win, document: doc });
  assert.match(element.innerHTML, /Kestrel Semiconductor/);
  assert.equal(doc.documentElement.lang, 'en');
  win.location.hash = '#gaps';
  handlers['win:hashchange']({});
  assert.match(element.innerHTML, /Fault-current interruption capture/);
  handlers['el:click']({ target: { closest: () => ({ getAttribute: () => 'zh-TW' }) } });
  assert.equal(app.state.lang, 'zh-TW');
  assert.equal(stored['kd-lang'], 'zh-TW');
  assert.equal(doc.documentElement.lang, 'zh-TW');
  assert.match(element.innerHTML, /規格缺口/);
  assert.match(doc.title, /800 VDC/);
});
