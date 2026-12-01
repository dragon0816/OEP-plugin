import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import test from 'node:test';
import { knowledgeEditionActivated } from '../src/manifest.ts';
import { checkManifestSchema } from '../src/json-schema.ts';
import { collectSource, packPlugin } from '../src/pack.ts';
import { PluginError } from '../src/zip.ts';
import { cleanup, copyTemplate, templates } from './helpers.ts';

type Manifest = Record<string, any>;
type Case = {
  name: string;
  template?: keyof typeof templates;
  edit?: (manifest: Manifest) => void;
  files?: Record<string, string | null>;
  /** true when the JSON Schema alone can see the problem; false for cross-field and payload rules. */
  schema: boolean;
  reason?: RegExp;
};

const enableSettings = { 'payload/page.json': readFileSync(join(templates.hello, 'payload', 'page.json'), 'utf8')
  .replace('"paragraphs":', '"settings": true, "paragraphs":') };
const bad = 'x'.repeat(161);
const invalid: Case[] = [
  { name: 'wrong format', edit: m => { m.format = 'oep.plugin/v2'; }, schema: true, reason: /format/ },
  { name: 'missing publisher', edit: m => { delete m.publisher; }, schema: true, reason: /publisher/ },
  { name: 'unknown top-level field', edit: m => { m.signingKeyId = 'k'; }, schema: true, reason: /signingKeyId/ },
  { name: 'a $schema key is an unknown field too', edit: m => { m.$schema = './schema.json'; }, schema: true },
  { name: 'one-segment id', edit: m => { m.id = 'hello'; }, schema: true, reason: /id must be/ },
  { name: 'upper-case id', edit: m => { m.id = 'Example.hello'; }, schema: true },
  { name: 'five-segment id', edit: m => { m.id = 'a.b.c.d.e'; }, schema: true },
  { name: 'non-SemVer version', edit: m => { m.version = '1.0'; }, schema: true, reason: /SemVer/ },
  { name: 'leading zero version', edit: m => { m.version = '01.0.0'; }, schema: false, reason: /SemVer/ },
  { name: 'invalid compatibility range', edit: m => { m.oepCompatibility = 'not a range'; }, schema: false, reason: /range/ },
  { name: 'blank publisher', edit: m => { m.publisher = '   '; }, schema: true },
  { name: 'publisher with a control character', edit: m => { m.publisher = 'Example\u0007'; }, schema: true },
  { name: 'publisher too long', edit: m => { m.publisher = bad; }, schema: true },
  { name: 'name with one locale', edit: m => { m.name = { en: 'Hello' }; }, schema: true, reason: /zh-TW/ },
  { name: 'unknown category', edit: m => { m.category = 'games'; }, schema: true },
  { name: 'unknown operation', edit: m => { m.permissions.operations.push('network.fetch'); }, schema: true },
  { name: 'repeated operation', edit: m => { m.permissions.operations.push('worker.run'); }, schema: true },
  { name: 'data operation without plugin-workspace', edit: m => { m.permissions.operations.push('data.read'); }, schema: false,
    reason: /dataScope/ },
  { name: 'knowledge scope without permission', edit: m => { m.permissions.knowledgeBases = ['*']; },
    schema: false, reason: /knowledge.read/ },
  { name: 'knowledge scope with an interior wildcard', edit: m => {
    m.permissions.operations.push('knowledge.read'); m.permissions.knowledgeBases = ['demo-*-suffix'];
  }, schema: true, reason: /knowledgeBases/ },
  { name: 'empty knowledge scope', edit: m => {
    m.permissions.operations.push('knowledge.read'); m.permissions.knowledgeBases = [];
  }, schema: true },
  { name: 'credentials without names', edit: m => { m.permissions.operations.push('credentials.use'); },
    schema: false, reason: /credentialNames/ },
  { name: 'credential names without permission', edit: m => { m.permissions.credentialNames = ['synthetic-deploy']; },
    schema: false, reason: /credentials.use/ },
  { name: 'host-reserved credential name', edit: m => {
    m.permissions.operations.push('credentials.use'); m.permissions.credentialNames = ['oep-synthetic'];
  }, schema: true, reason: /credentialNames/ },
  { name: 'wildcard outbound hostname', edit: m => { m.permissions.outboundHosts = ['*.example.invalid']; },
    schema: true, reason: /outboundHosts/ },
  { name: 'outbound hostname without worker permission', edit: m => {
    m.permissions.operations = []; m.permissions.outboundHosts = ['example.invalid'];
  }, schema: false, reason: /worker.run/ },
  { name: 'activation worker missing from permissions', edit: m => {
    m.events[0].type = knowledgeEditionActivated; m.events[0].handler = { kind: 'worker', worker: 'example.hello.other' };
  }, schema: false, reason: /permissions.workers/ },
  { name: 'custom event with a worker handler', edit: m => {
    m.events[0].handler = { kind: 'worker', worker: m.permissions.workers[0] };
  }, schema: false, reason: /only for/ },
  { name: 'activation worker with effects', edit: m => {
    m.events[0].type = knowledgeEditionActivated; m.events[0].handler = { kind: 'worker', worker: m.permissions.workers[0] };
    m.events[0].effects = ['files'];
  }, schema: false, reason: /worker handler/ },
  { name: 'settings without data permissions', files: enableSettings, schema: false, reason: /settings/ },
  { name: 'settings on a panel', files: enableSettings, edit: m => {
    m.permissions.dataScope = 'plugin-workspace'; m.permissions.operations.push('data.read', 'data.write');
    m.components.panels.push(m.components.pages.pop());
  }, schema: false, reason: /settings/ },
  { name: 'unknown model broker', edit: m => { m.permissions.modelBroker = 'any'; }, schema: true },
  { name: 'worker.run without workers', edit: m => { m.permissions.workers = []; }, schema: false, reason: /worker/ },
  { name: 'worker not listed in permissions', edit: m => {
    m.components.pythonWorkers.push({ id: 'example.hello.other', version: '1.0.0', entry: 'greet.py' });
  }, schema: false, reason: /permissions\.workers/ },
  { name: 'component outside the plugin namespace', edit: m => {
    m.components.pythonWorkers[0].id = 'other.hello.greet'; m.permissions.workers = ['other.hello.greet'];
  }, schema: false, reason: /must start with "example\.hello\."/ },
  { name: 'missing component array', edit: m => { delete m.components.panels; }, schema: true, reason: /panels/ },
  { name: 'entry that is not in the payload', edit: m => { m.components.pythonWorkers[0].entry = 'missing.py'; }, schema: false,
    reason: /missing\.py/ },
  { name: 'worker entry with the wrong extension', edit: m => { m.components.pythonWorkers[0].entry = 'page.json'; }, schema: true },
  { name: 'timeout below the minimum', edit: m => { m.components.pythonWorkers[0].timeoutMs = 999; }, schema: true },
  { name: 'reserved Windows name in an entry', edit: m => { m.components.pythonWorkers[0].entry = 'con.py'; }, schema: true },
  { name: 'owner event with effects', edit: m => { m.events[0].effects = ['files']; }, schema: false, reason: /owner handler/ },
  { name: 'assistant handler without assistantId', edit: m => { m.events[0].handler = { kind: 'assistant' }; }, schema: true },
  { name: 'workflow handler with an invalid reference', edit: m => {
    m.events[0].handler = { kind: 'workflow', assistantId: 'main', workflow: 'summarize' };
  }, schema: true },
  { name: 'event type outside the namespace', edit: m => { m.events[0].type = 'example.other.greeting'; }, schema: false },
  { name: 'repeated event type', edit: m => { m.events.push(structuredClone(m.events[0])); }, schema: false, reason: /duplicates/ },
  { name: 'important is the only other importance', edit: m => { m.events[0].importance = 'urgent'; }, schema: true },
  { name: 'page catalog with an extra key', files: { 'payload/en.json': '{"page.title":"a","page.instructions":"b","action.run":"c","extra":"d"}' },
    schema: false, reason: /exactly the view's keys/ },
  { name: 'page catalog missing a key', files: { 'payload/zh-tw.json': '{"page.title":"a","page.instructions":"b"}' }, schema: false },
  { name: 'page action for an unlisted worker', files: {
    'payload/page.json': '{"format":"oep.plugin.page/v1","paragraphs":["page.instructions"],"actions":[{"worker":"example.hello.nope","labelKey":"action.run"}]}',
  }, schema: false, reason: /permissions\.workers/ },
  { name: 'repeated JSON key', files: { 'payload/page.json': '{"format":"oep.plugin.page/v1","format":"oep.plugin.page/v1","paragraphs":[]}' },
    schema: false, reason: /repeats the key/ },
  { name: 'review type without review.submit', template: 'knowledge', edit: m => {
    m.permissions.operations = m.permissions.operations.filter((op: string) => op !== 'review.submit');
  }, schema: false, reason: /review\.submit/ },
  { name: 'review type naming an undeclared schema', template: 'knowledge', edit: m => {
    m.components.reviewTypes[0].schema = 'example.glossary.other';
  }, schema: false, reason: /data schema/ },
  { name: 'collection without data operations', template: 'knowledge', edit: m => {
    m.components.collections.push({ id: 'example.glossary.terms', version: '1.0.0', schema: 'example.glossary.schema',
      uniqueKey: 'term', readScope: 'plugin-workspace', writeScope: 'plugin-workspace', requiresReview: true });
  }, schema: false, reason: /data\.read/ },
  { name: 'data schema that is not a JSON object', template: 'knowledge', files: { 'payload/schema.json': '["term"]' }, schema: false },
  { name: 'intake source not granted', template: 'knowledge', edit: m => {
    m.components.intake = [{ format: 'oep.plugin.intake/v1', id: 'example.glossary.inbox', description: { en: 'a', 'zh-TW': 'b' },
      sources: [{ type: 'web', page: 'example.glossary.page' }], match: { kinds: ['file'] }, handler: { worker: 'example.glossary.extract' } }];
  }, schema: false, reason: /intakeSources/ },
  { name: 'intake host pattern for a file rule', template: 'knowledge', edit: m => {
    m.permissions.intakeSources = ['web'];
    m.components.intake = [{ format: 'oep.plugin.intake/v1', id: 'example.glossary.inbox', description: { en: 'a', 'zh-TW': 'b' },
      sources: [{ type: 'web', page: 'example.glossary.page' }], match: { kinds: ['file'], hosts: ['example.invalid'] },
      handler: { worker: 'example.glossary.extract' } }];
  }, schema: false, reason: /url/ },
  { name: 'reserved bi pipeline', template: 'knowledge', edit: m => {
    m.permissions.intakeSources = ['web'];
    m.components.intake = [{ format: 'oep.plugin.intake/v1', id: 'example.glossary.inbox', description: { en: 'a', 'zh-TW': 'b' },
      sources: [{ type: 'web', page: 'example.glossary.page' }], match: { kinds: ['file'] },
      handler: { worker: 'example.glossary.extract', pipeline: 'bi' } }];
  }, schema: false },
];

const valid: Case[] = [
  { name: 'activation worker, scopes and settings page', files: enableSettings, edit: m => {
    m.permissions.dataScope = 'plugin-workspace';
    m.permissions.operations.push('knowledge.read', 'credentials.use', 'data.read', 'data.write');
    m.permissions.knowledgeBases = ['demo-*', 'synthetic/glossary', '範例'];
    m.permissions.credentialNames = ['synthetic-deploy'];
    m.permissions.outboundHosts = ['example.invalid'];
    m.events[0].type = knowledgeEditionActivated;
    m.events[0].handler = { kind: 'worker', worker: m.permissions.workers[0] };
  }, schema: true },
  { name: 'hello template', schema: true },
  { name: 'knowledge template', template: 'knowledge', schema: true },
  { name: 'no optional name, category or events', edit: m => { delete m.name; delete m.category; delete m.events; }, schema: true },
  { name: 'assistant, skill and workflow handlers with effects', edit: m => {
    m.events = [
      { ...m.events[0], type: 'example.hello.a', handler: { kind: 'assistant', assistantId: 'main' }, effects: ['files'] },
      { ...m.events[0], type: 'example.hello.b', handler: { kind: 'skill', assistantId: 'main', skill: 'example-skill' } },
      { ...m.events[0], type: 'example.hello.c', importance: 'important',
        handler: { kind: 'workflow', assistantId: 'main', workflow: 'example/summarize@1.0.0' }, effects: ['workbook', 'mcp:' + 'a'.repeat(64)] },
    ];
  }, schema: true },
  { name: 'intake rule for web files', template: 'knowledge', edit: m => {
    m.permissions.intakeSources = ['web', 'telegram'];
    m.components.intake = [{ format: 'oep.plugin.intake/v1', id: 'example.glossary.inbox', description: { en: 'Glossary file', 'zh-TW': '詞彙檔' },
      sources: [{ type: 'web', page: 'example.glossary.page' }, { type: 'telegram', assistant: 'agent-example', account: 'telegram-example' }],
      match: { kinds: ['file'], extensions: ['.txt'], mimeTypes: ['text/plain'], maxBytes: 65536 },
      handler: { worker: 'example.glossary.extract' },
      settings: [{ key: 'language', label: { en: 'Language', 'zh-TW': '語言' }, required: false, default: 'en' }], priority: 5, default: true }];
  }, schema: true },
  { name: 'pre-release version and wide range', edit: m => { m.version = '2.0.0-beta.1+build.5'; m.oepCompatibility = '^1.0.15 || ^2.0.0'; },
    schema: true },
];

function attempt(item: Case) {
  const root = copyTemplate(item.template ?? 'hello', item.edit, item.files);
  try {
    let schemaIssues: ReturnType<typeof checkManifestSchema>;
    try { schemaIssues = checkManifestSchema(collectSource(root).manifest); } catch { schemaIssues = [{ path: '/', message: 'source error' }]; }
    let error: unknown;
    try { packPlugin(root); } catch (caught) { error = caught; }
    return { schemaIssues, error };
  } finally { cleanup(root); }
}

for (const item of invalid) {
  test(`rejects: ${item.name}`, () => {
    const { schemaIssues, error } = attempt(item);
    assert.ok(error instanceof PluginError, 'the host-parity parser must reject it');
    if (item.reason) assert.match(String(error.reason), item.reason);
    assert.equal(schemaIssues.length > 0, item.schema,
      `schema ${item.schema ? 'should' : 'should not'} catch this: ${JSON.stringify(schemaIssues)}`);
  });
}

for (const item of valid) {
  test(`accepts: ${item.name}`, () => {
    const { schemaIssues, error } = attempt(item);
    assert.equal(error, undefined, String((error as PluginError | undefined)?.reason));
    assert.deepEqual(schemaIssues, []);
  });
}

test('the packed manifest also matches the schema (files list included)', () => {
  for (const name of ['hello', 'knowledge'] as const) {
    const { bytes } = packPlugin(templates[name]);
    const manifest = JSON.parse(readFileSync(join(templates[name], 'manifest.json'), 'utf8'));
    assert.ok(bytes.length > 0);
    assert.deepEqual(checkManifestSchema({ ...manifest, files: packPlugin(templates[name]).manifest.files }), []);
  }
});
