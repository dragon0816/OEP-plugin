// Host-parity manifest and package parser for oep.plugin/v1.
// Every acceptance rule here is equal to OEP `apps/adapter/src/plugins/package.ts`.
// The only difference is that a failed rule carries a readable reason for authors.
// OEP's contract test (tests/contract/plugin-sdk.test.ts) fails when the host rules change
// without a matching update of schema/manifest.schema.json and the SDK contract version.
import { createHash } from 'node:crypto';
import semver from 'semver';
import { fileLimit, intakeByteLimit, manifestLimit } from './limits.ts';
import { payloadPath, readArchive, requirePlugin } from './zip.ts';
import type { EventHandler, IntakeSelector, Localized, PluginManifest, View } from './manifest.ts';
import {
  categories, dataScopes, eventImportance, handlerKinds, intakeKinds, intakeSources, knowledgeEditionActivated,
  locales, modelBrokers, operations, sourceBrokers, type IntakeKind, type Operation,
} from './manifest.ts';

export const pluginID = /^[a-z][a-z\d-]{0,29}(?:\.[a-z][a-z\d-]{0,29}){1,3}$/;
export const digestPattern = /^[a-f\d]{64}$/;
export const sha256 = (bytes: Uint8Array) => createHash('sha256').update(bytes).digest('hex');
export const knowledgeBasePattern = /^(?:\*|[\p{L}\p{N}][\p{L}\p{N}._:@/-]{0,191}\*?)$/u;
export const credentialName = /^(?!oep-)[a-z][a-z0-9-]{0,62}$/;
export const networkHost = /^(?:[a-z\d](?:[a-z\d-]{0,61}[a-z\d])?\.)+[a-z](?:[a-z\d-]{0,61}[a-z\d])?$/;
export const compatibleWith = (oepVersion: string, range: string) => semver.satisfies(oepVersion, range);

const workflowIdentity = /^[a-z0-9][a-z0-9_.-]{0,127}$/i;
const workflowVersion = /^\d+\.\d+\.\d+(?:-[\w.-]+)?(?:\+[\w.-]+)?$/;
/** Canonical `namespace/name@version` Workflow reference, as OEP `capability-library.ts` reads it. */
export function workflowRef(value: unknown): string | undefined {
  if (typeof value !== 'string') return undefined;
  const match = /^([^/]+)\/([^@]+)@(.+)$/.exec(value);
  if (!match) return undefined;
  const [, namespace, name, version] = match;
  return workflowIdentity.test(namespace) && workflowIdentity.test(name) && version.length <= 80 &&
    workflowVersion.test(version) ? `${namespace}/${name}@${version}` : undefined;
}

export function strictJSON(bytes: Uint8Array, where = 'JSON'): unknown {
  let source = '';
  let parsed: unknown;
  try {
    source = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes);
    parsed = JSON.parse(source);
  } catch { requirePlugin(false, 'invalid-package', `${where} is not UTF-8 JSON without a byte order mark`); }
  const levels: (Set<string> | null)[] = [];
  // JSON.parse checks grammar first. Quoted tokens include their escaped delimiters.
  for (const token of source.matchAll(/"(?:[^"\\]|\\.)*"\s*:?|[{}\[\]]/g)) {
    const value = token[0];
    if (value === '{') levels.push(new Set());
    else if (value === '[') levels.push(null);
    else if (value === '}' || value === ']') levels.pop();
    else if (value.endsWith(':')) {
      const key = JSON.parse(value.slice(0, -1)) as string;
      const fields = levels.at(-1);
      requirePlugin(fields && !fields.has(key), 'invalid-package', `${where} repeats the key ${JSON.stringify(key)}`);
      fields.add(key);
    }
  }
  return parsed;
}

function object(value: unknown, required: readonly string[], optional: readonly string[] = [], where = 'object') {
  requirePlugin(value && typeof value === 'object' && !Array.isArray(value), 'invalid-package', `${where} must be an object`);
  const record = value as Record<string, unknown>;
  const missing = required.filter((key) => !Object.hasOwn(record, key));
  const unknown = Object.keys(record).filter((key) => !required.includes(key) && !optional.includes(key));
  requirePlugin(!missing.length && !unknown.length, 'invalid-package',
    `${where}: ${[missing.length && 'missing ' + missing.join(', '), unknown.length && 'unknown ' + unknown.join(', ')].filter(Boolean).join('; ')}`);
  return record;
}

function string(value: unknown, limit = 160, where = 'value') {
  requirePlugin(typeof value === 'string' && value.trim() && value.length <= limit && !/[\p{Cc}\p{Cf}\p{Cs}]/u.test(value),
    'invalid-package', `${where} must be non-blank text of at most ${limit} characters without control or format characters`);
  return value;
}

function array<T>(value: unknown, parse: (item: unknown, index: number) => T, limit = 32, where = 'list') {
  requirePlugin(Array.isArray(value) && value.length <= limit, 'invalid-package', `${where} must be a list of at most ${limit} items`);
  return value.map((item, index) => parse(item, index));
}

function unique(values: readonly string[], where = 'list') {
  requirePlugin(new Set(values).size === values.length, 'invalid-package', `${where} has duplicates`);
}

export function version(value: unknown, where = 'version') {
  const text = string(value, 64, where);
  requirePlugin(/^\d+\.\d+\.\d+(?:-[a-z\d.-]+)?(?:\+[a-z\d.-]+)?$/i.test(text) && semver.valid(text),
    'invalid-package', `${where} must be SemVer such as 1.0.0`);
  return text;
}

export const keyPattern = /^[a-z][a-z\d]*(?:[.-][a-z\d]+)*$/;
const messageKey = (value: unknown, where = 'key') => {
  const text = string(value, 80, where);
  requirePlugin(keyPattern.test(text), 'invalid-package', `${where} must be lowercase words joined by dots or hyphens`);
  return text;
};

const localized = (value: unknown, where = 'text'): Localized => {
  const labels = object(value, locales, [], where);
  return { 'zh-TW': string(labels['zh-TW'], 240, where + '.zh-TW'), en: string(labels.en, 240, where + '.en') };
};

function choice<T extends string>(value: unknown, choices: readonly T[], where = 'value'): T {
  requirePlugin(choices.includes(value as T), 'invalid-package', `${where} must be one of ${choices.join(', ')}`);
  return value as T;
}

export function parseManifest(raw: Buffer): PluginManifest {
  requirePlugin(raw.length <= manifestLimit, 'invalid-package', 'manifest.json exceeds 128 KiB');
  const manifest = object(strictJSON(raw, 'manifest.json'), ['format', 'id', 'version', 'publisher', 'oepCompatibility',
    'permissions', 'components', 'files'], ['name', 'category', 'events'], 'manifest');
  requirePlugin(manifest.format === 'oep.plugin/v1', 'invalid-package', 'format must be oep.plugin/v1');
  const id = string(manifest.id, 160, 'id');
  requirePlugin(pluginID.test(id), 'invalid-package', 'id must be 2-4 dot-separated lowercase segments such as example.hello');
  const label = manifest.name === undefined ? undefined : object(manifest.name, locales, [], 'name');
  const name: Localized = label ? { 'zh-TW': string(label['zh-TW'], 160, 'name.zh-TW'), en: string(label.en, 160, 'name.en') } :
    { 'zh-TW': id, en: id };
  const category = manifest.category === undefined ? undefined : choice(manifest.category, categories, 'category');
  const publisher = string(manifest.publisher, 160, 'publisher');
  const oepCompatibility = string(manifest.oepCompatibility, 256, 'oepCompatibility');
  requirePlugin(semver.validRange(oepCompatibility) !== null, 'invalid-package', 'oepCompatibility must be a SemVer range');
  const files = array(manifest.files, (item, index) => {
    const where = `files[${index}]`;
    const row = object(item, ['path', 'size', 'sha256'], [], where);
    const path = string(row.path, 200, where + '.path');
    const digest = string(row.sha256, 64, where + '.sha256');
    requirePlugin(payloadPath(path) && typeof row.size === 'number' && Number.isSafeInteger(row.size) &&
      row.size >= 0 && row.size <= fileLimit && digestPattern.test(digest), 'invalid-package', `${where} has an invalid path, size or digest`);
    return { path, size: row.size, sha256: digest };
  }, 256, 'files');
  unique(files.map((file) => file.path.toLowerCase()), 'files (case-insensitive paths)');
  const fileNames = new Set(files.map((file) => file.path));
  const file = (value: unknown, extension: string, where: string) => {
    const path = string(value, 200, where);
    requirePlugin(path.endsWith(extension) && fileNames.has(path), 'invalid-package',
      `${where} must name a ${extension} file under payload/ (got ${JSON.stringify(path)})`);
    return path;
  };
  const componentID = (value: unknown, where = 'component id') => {
    const name = string(value, 160, where);
    requirePlugin(name.startsWith(id + '.') && keyPattern.test(name), 'invalid-package',
      `${where} must start with "${id}." and use lowercase words (got ${JSON.stringify(name)})`);
    return name;
  };
  const events = array(manifest.events === undefined ? [] : manifest.events, (value, index) => {
    const where = `events[${index}]`;
    const event = object(value, ['type', 'description', 'importance', 'handler'], ['effects'], where);
    const handler = object(event.handler, ['kind'], ['assistantId', 'skill', 'workflow', 'worker'], where + '.handler');
    const type = event.type === knowledgeEditionActivated ? knowledgeEditionActivated : componentID(event.type, where + '.type');
    const kind = choice(handler.kind, handlerKinds, where + '.handler.kind');
    let target: EventHandler;
    if (kind === 'owner') {
      object(handler, ['kind'], [], where + '.handler');
      target = { kind };
    } else if (kind === 'worker') {
      object(handler, ['kind', 'worker'], [], where + '.handler');
      requirePlugin(type === knowledgeEditionActivated, 'invalid-package', `${where}: worker handlers are only for ${knowledgeEditionActivated}`);
      target = { kind, worker: componentID(handler.worker, where + '.handler.worker') };
    } else {
      object(handler, kind === 'assistant' ? ['kind', 'assistantId'] : ['kind', 'assistantId', kind], [], where + '.handler');
      const assistantId = string(handler.assistantId, 80, where + '.handler.assistantId');
      requirePlugin(/^[a-z\d][a-z\d_-]*$/.test(assistantId), 'invalid-package', `${where}.handler.assistantId is invalid`);
      if (kind === 'skill') {
        const skill = string(handler.skill, 64, where + '.handler.skill');
        requirePlugin(/^[a-z\d]+(?:-[a-z\d]+)*$/.test(skill), 'invalid-package', `${where}.handler.skill is invalid`);
        target = { kind, assistantId, skill };
      } else if (kind === 'workflow') {
        const workflow = string(handler.workflow, 338, where + '.handler.workflow');
        requirePlugin(workflowRef(workflow) === workflow, 'invalid-package', `${where}.handler.workflow must be namespace/name@version`);
        target = { kind, assistantId, workflow };
      } else target = { kind, assistantId };
    }
    const effects = event.effects === undefined ? undefined : array(event.effects, (value, at) => {
      const effect = string(value, 100, `${where}.effects[${at}]`);
      requirePlugin(/^(?:files|workbook|(?:workflow|mcp):[a-f0-9]{64})$/.test(effect), 'invalid-package',
        `${where}.effects[${at}] must be files, workbook, workflow:<sha256> or mcp:<sha256>`);
      return effect;
    }, 32, where + '.effects');
    unique(effects ?? [], where + '.effects');
    requirePlugin(!effects?.length || kind !== 'owner' && kind !== 'worker', 'invalid-package',
      `${where}: the ${kind} handler cannot declare effects`);
    return { type, description: localized(event.description, where + '.description'),
      importance: choice(event.importance, eventImportance, where + '.importance'), handler: target,
      ...(effects?.length && { effects }) };
  }, 16, 'events');
  unique(events.map(({ type }) => type), 'events[].type');
  const requested = object(manifest.permissions, ['operations', 'dataScope', 'workers', 'modelBroker', 'sourceBroker'],
    ['intakeSources', 'knowledgeBases', 'credentialNames', 'outboundHosts'], 'permissions');
  const scopes = (field: string, limit: number, pattern: RegExp, count = 32) => {
    const where = 'permissions.' + field;
    const entries = array(requested[field], item => {
      const name = string(item, limit, where + '[]');
      requirePlugin(pattern.test(name), 'invalid-package', `${where} has an invalid entry: ${JSON.stringify(name)}`);
      return name;
    }, count, where);
    unique(entries, where);
    requirePlugin(entries.length > 0, 'invalid-package', `${where} must not be empty`);
    return entries;
  };
  const permissions = {
    operations: array(requested.operations, (operation): Operation => choice(operation, operations, 'permissions.operations[]'),
      32, 'permissions.operations'),
    dataScope: choice(requested.dataScope, dataScopes, 'permissions.dataScope'),
    workers: array(requested.workers, (value) => componentID(value, 'permissions.workers[]'), 32, 'permissions.workers'),
    modelBroker: choice(requested.modelBroker, modelBrokers, 'permissions.modelBroker'),
    sourceBroker: choice(requested.sourceBroker, sourceBrokers, 'permissions.sourceBroker'),
    ...(requested.intakeSources !== undefined && {
      intakeSources: array(requested.intakeSources, value => choice(value, intakeSources, 'permissions.intakeSources[]'), 4,
        'permissions.intakeSources'),
    }),
    ...(requested.knowledgeBases !== undefined && { knowledgeBases: scopes('knowledgeBases', 385, knowledgeBasePattern) }),
    ...(requested.credentialNames !== undefined && { credentialNames: scopes('credentialNames', 63, credentialName, 16) }),
    ...(requested.outboundHosts !== undefined && { outboundHosts: scopes('outboundHosts', 253, networkHost) }),
  };
  unique(permissions.operations, 'permissions.operations');
  unique(permissions.workers, 'permissions.workers');
  unique(permissions.intakeSources ?? [], 'permissions.intakeSources');
  requirePlugin(!permissions.operations.some((op) => op.startsWith('data.')) || permissions.dataScope === 'plugin-workspace',
    'invalid-package', 'data.read and data.write need permissions.dataScope "plugin-workspace"');

  requirePlugin(!permissions.knowledgeBases || permissions.operations.includes('knowledge.read'), 'invalid-package',
    'permissions.knowledgeBases needs knowledge.read');
  requirePlugin(permissions.operations.includes('credentials.use') === Boolean(permissions.credentialNames), 'invalid-package',
    'declare credentials.use and permissions.credentialNames together');
  requirePlugin(!(permissions.credentialNames || permissions.outboundHosts) || permissions.operations.includes('worker.run'),
    'invalid-package', 'permissions.credentialNames and permissions.outboundHosts need worker.run');
  requirePlugin(events.every(({ handler }) => handler.kind !== 'worker' || permissions.workers.includes(handler.worker)),
    'invalid-package', 'event handlers must name a worker listed in permissions.workers');

  const definitions = object(manifest.components, ['skills', 'workflows', 'pythonWorkers', 'dataSchemas',
    'pages', 'panels', 'reviewTypes', 'collections'], ['intake'], 'components');
  const entry = (extension: string, kind: string) => (value: unknown, index: number) => {
    const where = `components.${kind}[${index}]`;
    const component = object(value, ['id', 'version', 'entry'], [], where);
    return { id: componentID(component.id, where + '.id'), version: version(component.version, where + '.version'),
      entry: file(component.entry, extension, where + '.entry') };
  };
  const view = (kind: string) => (value: unknown, index: number) => {
    const where = `components.${kind}[${index}]`;
    const component = object(value, ['id', 'version', 'entry', 'titleKey', 'strings'], [], where);
    const strings = object(component.strings, locales, [], where + '.strings');
    return { id: componentID(component.id, where + '.id'), version: version(component.version, where + '.version'),
      entry: file(component.entry, '.json', where + '.entry'), titleKey: messageKey(component.titleKey, where + '.titleKey'),
      strings: { 'zh-TW': file(strings['zh-TW'], '.json', where + '.strings.zh-TW'), en: file(strings.en, '.json', where + '.strings.en') } };
  };
  const components = {
    skills: array(definitions.skills, entry('.json', 'skills'), 32, 'components.skills'),
    workflows: array(definitions.workflows, entry('.json', 'workflows'), 32, 'components.workflows'),
    pythonWorkers: array(definitions.pythonWorkers, (value, index) => {
      const where = `components.pythonWorkers[${index}]`;
      const worker = object(value, ['id', 'version', 'entry'], ['dependencies', 'timeoutMs'], where);
      const dependencies = array(worker.dependencies ?? [], (value, at) => {
        const dependency = object(value, ['distribution', 'module'], [], `${where}.dependencies[${at}]`);
        const distribution = string(dependency.distribution, 80, `${where}.dependencies[${at}].distribution`);
        const module = string(dependency.module, 80, `${where}.dependencies[${at}].module`);
        requirePlugin(/^[a-z\d][a-z\d_.-]*$/i.test(distribution) && /^[a-z_][a-z\d_]*$/i.test(module), 'invalid-package',
          `${where}.dependencies[${at}] has an invalid distribution or module name`);
        return { distribution, module };
      }, 16, where + '.dependencies');
      unique(dependencies.map(({ distribution }) => distribution.toLowerCase().replace(/[._-]+/g, '-')), where + '.dependencies');
      const timeoutMs = worker.timeoutMs ?? 120_000;
      requirePlugin(typeof timeoutMs === 'number' && Number.isSafeInteger(timeoutMs) && timeoutMs >= 1_000 && timeoutMs <= 600_000,
        'invalid-package', `${where}.timeoutMs must be an integer from 1000 to 600000`);
      return { ...entry('.py', 'pythonWorkers')({ id: worker.id, version: worker.version, entry: worker.entry }, index),
        dependencies, timeoutMs };
    }, 32, 'components.pythonWorkers'),
    dataSchemas: array(definitions.dataSchemas, entry('.json', 'dataSchemas'), 32, 'components.dataSchemas'),
    pages: array(definitions.pages, view('pages'), 32, 'components.pages'),
    panels: array(definitions.panels, view('panels'), 32, 'components.panels'),
    reviewTypes: array(definitions.reviewTypes, (value, index) => {
      const where = `components.reviewTypes[${index}]`;
      const item = object(value, ['id', 'version', 'schema'], [], where);
      return { id: componentID(item.id, where + '.id'), version: version(item.version, where + '.version'),
        schema: componentID(item.schema, where + '.schema') };
    }, 32, 'components.reviewTypes'),
    collections: array(definitions.collections, (value, index) => {
      const where = `components.collections[${index}]`;
      const item = object(value, ['id', 'version', 'schema', 'uniqueKey', 'readScope', 'writeScope', 'requiresReview'], [], where);
      requirePlugin(typeof item.requiresReview === 'boolean', 'invalid-package', `${where}.requiresReview must be true or false`);
      return { id: componentID(item.id, where + '.id'), version: version(item.version, where + '.version'),
        schema: componentID(item.schema, where + '.schema'), uniqueKey: messageKey(item.uniqueKey, where + '.uniqueKey'),
        readScope: choice(item.readScope, ['plugin-workspace'] as const, where + '.readScope'),
        writeScope: choice(item.writeScope, ['plugin-workspace'] as const, where + '.writeScope'), requiresReview: item.requiresReview };
    }, 32, 'components.collections'),
    intake: array(definitions.intake === undefined ? [] : definitions.intake, (value, index) => {
      const where = `components.intake[${index}]`;
      const rule = object(value, ['format', 'id', 'description', 'sources', 'match', 'handler'], ['settings', 'priority', 'default'], where);
      requirePlugin(rule.format === 'oep.plugin.intake/v1', 'invalid-package', `${where}.format must be oep.plugin.intake/v1`);
      const selectors = array(rule.sources, (value, at): IntakeSelector => {
        const at_ = `${where}.sources[${at}]`;
        const selector = object(value, ['type'], ['assistant', 'account', 'page'], at_);
        const type = choice(selector.type, intakeSources, at_ + '.type');
        requirePlugin(permissions.intakeSources?.includes(type), 'invalid-package', `${at_}: add "${type}" to permissions.intakeSources`);
        if (type === 'web') return { type, page: componentID(object(value, ['type', 'page'], [], at_).page, at_ + '.page') };
        if (type === 'schedule') { object(value, ['type'], [], at_); return { type }; }
        object(value, ['type', 'assistant'], type === 'telegram' ? ['account'] : [], at_);
        const assistant = string(selector.assistant, 80, at_ + '.assistant');
        requirePlugin(/^[a-z][a-z\d-]*$/.test(assistant) && (assistant !== 'bi' || id === 'oep.bi-knowledge'), 'invalid-package',
          `${at_}.assistant is invalid or reserved`);
        const account = selector.account === undefined ? undefined : string(selector.account, 100, at_ + '.account');
        requirePlugin(account === undefined || /^telegram-[a-z\d-]+$/.test(account), 'invalid-package', `${at_}.account is invalid`);
        return { type, assistant, ...(account && { account }) } as IntakeSelector;
      }, 12, where + '.sources');
      requirePlugin(selectors.length > 0, 'invalid-package', `${where}.sources must not be empty`);
      unique(selectors.map(selector => JSON.stringify(selector)), where + '.sources');
      requirePlugin(permissions.sourceBroker === 'approved-sources' && permissions.operations.includes('worker.run'), 'invalid-package',
        `${where}: intake needs sourceBroker "approved-sources" and the worker.run operation`);
      const match = object(rule.match, ['kinds'], ['schemes', 'hosts', 'extensions', 'mimeTypes', 'maxBytes'], where + '.match');
      const kinds = array(match.kinds, value => choice(value, intakeKinds, where + '.match.kinds[]'), 3, where + '.match.kinds');
      requirePlugin(kinds.length > 0, 'invalid-package', `${where}.match.kinds must not be empty`);
      unique(kinds, where + '.match.kinds');
      function patterns(value: unknown, kind: IntakeKind, pattern: RegExp, field: string) {
        if (value === undefined) return;
        const values = array(value, item => string(item, 150, `${where}.match.${field}[]`), 24, `${where}.match.${field}`);
        requirePlugin(kinds.includes(kind) && values.length > 0 && values.every(item => pattern.test(item)), 'invalid-package',
          `${where}.match.${field} needs kind "${kind}" and valid non-empty values`);
        unique(values, `${where}.match.${field}`);
        return values;
      }
      const maxBytes = match.maxBytes;
      requirePlugin(maxBytes === undefined || typeof maxBytes === 'number' && Number.isSafeInteger(maxBytes) &&
        maxBytes >= 1 && maxBytes <= intakeByteLimit, 'invalid-package', `${where}.match.maxBytes must be 1 to ${intakeByteLimit}`);
      const handler = object(rule.handler, ['worker'], ['pipeline'], where + '.handler');
      const worker = componentID(handler.worker, where + '.handler.worker');
      const pipeline = handler.pipeline === undefined ? undefined : choice(handler.pipeline, ['bi'] as const, where + '.handler.pipeline');
      requirePlugin(permissions.workers.includes(worker) && (!pipeline || id === 'oep.bi-knowledge' &&
        worker === 'oep.bi-knowledge.document'), 'invalid-package', `${where}.handler.worker must be listed in permissions.workers`);
      const settings = array(rule.settings === undefined ? [] : rule.settings, (value, at) => {
        const at_ = `${where}.settings[${at}]`;
        const setting = object(value, ['key', 'label', 'required'], ['default'], at_);
        requirePlugin(typeof setting.required === 'boolean', 'invalid-package', `${at_}.required must be true or false`);
        return { key: messageKey(setting.key, at_ + '.key'), label: localized(setting.label, at_ + '.label'), required: setting.required,
          default: setting.default === undefined ? undefined : string(setting.default, 240, at_ + '.default') };
      }, 12, where + '.settings');
      unique(settings.map(setting => setting.key), where + '.settings[].key');
      const priority = rule.priority === undefined ? 0 : rule.priority;
      requirePlugin(typeof priority === 'number' && Number.isInteger(priority) && priority >= -1000 && priority <= 1000,
        'invalid-package', `${where}.priority must be an integer from -1000 to 1000`);
      requirePlugin(rule.default === undefined || typeof rule.default === 'boolean', 'invalid-package', `${where}.default must be a boolean`);
      return { format: 'oep.plugin.intake/v1' as const, id: componentID(rule.id, where + '.id'),
        description: localized(rule.description, where + '.description'), sources: selectors,
        match: { kinds, schemes: patterns(match.schemes, 'url', /^https?$/, 'schemes'),
          hosts: patterns(match.hosts, 'url', /^(?:\*\.)?(?:[a-z\d](?:[a-z\d-]{0,61}[a-z\d])?\.)+[a-z](?:[a-z\d-]{0,61}[a-z\d])?$/, 'hosts'),
          extensions: patterns(match.extensions, 'file', /^\.[a-z\d]{1,16}$/, 'extensions'),
          mimeTypes: patterns(match.mimeTypes, 'file', /^[a-z\d][a-z\d.+-]*\/[a-z\d][a-z\d.+-]*$/, 'mimeTypes'), maxBytes },
        handler: { worker, pipeline }, settings, priority, default: rule.default === true };
    }, 16, 'components.intake'),
  };
  unique(Object.values(components).flat().map((item) => item.id), 'component ids');
  requirePlugin(permissions.workers.every((worker) => components.pythonWorkers.some(({ id }) => id === worker)),
    'invalid-package', 'every permissions.workers entry must be a declared python worker');
  requirePlugin(permissions.operations.includes('worker.run') === (permissions.workers.length > 0),
    'invalid-package', 'declare worker.run exactly when permissions.workers is not empty');
  requirePlugin(components.pythonWorkers.every(({ id }) => permissions.workers.includes(id)),
    'invalid-package', 'every python worker must be listed in permissions.workers');
  requirePlugin(components.collections.length === 0 ||
    permissions.operations.includes('data.read') && permissions.operations.includes('data.write'),
  'invalid-package', 'collections need the data.read and data.write operations');
  requirePlugin(components.reviewTypes.length === 0 || permissions.operations.includes('review.submit'),
    'invalid-package', 'review types need the review.submit operation');
  requirePlugin(components.intake.every(rule => rule.sources.every(selector => selector.type !== 'web' ||
    components.pages.some(page => page.id === selector.page))), 'invalid-package', 'a web intake source must name a declared page');
  requirePlugin([...components.reviewTypes, ...components.collections].every(({ schema }) =>
    components.dataSchemas.some(({ id }) => id === schema)), 'invalid-package', 'review types and collections must name a declared data schema');
  return { id, version: version(manifest.version), name, category, publisher, oepCompatibility, permissions, components, files, events };
}

function readViews(manifest: PluginManifest, payload: ReadonlyMap<string, Buffer>) {
  const views: View[] = [];
  const json = (path: string) => {
    const bytes = payload.get('payload/' + path);
    requirePlugin(bytes && bytes.length <= manifestLimit, 'invalid-package', `payload/${path} is missing or exceeds 128 KiB`);
    return strictJSON(bytes, 'payload/' + path);
  };
  for (const component of [...manifest.components.pages, ...manifest.components.panels]) {
    const where = component.entry;
    const page = object(json(component.entry), ['format', 'paragraphs'], ['actions', 'settings'], where);
    requirePlugin(page.format === 'oep.plugin.page/v1', 'invalid-package', `${where}: format must be oep.plugin.page/v1`);
    const settings = page.settings;
    requirePlugin(settings === undefined || settings === true && manifest.components.pages.some(({ id }) => id === component.id) &&
      manifest.permissions.operations.includes('data.read') && manifest.permissions.operations.includes('data.write'),
    'invalid-package', `${where}: settings must be true and requires a page with data.read and data.write`);
    const keys = array(page.paragraphs, (value) => messageKey(value, where + ' paragraph key'), 16, where + ' paragraphs');
    const actions = array(page.actions ?? [], (value, index) => {
      const at = `${where} actions[${index}]`;
      const action = object(value, ['worker', 'labelKey'], ['panel', 'reviewType'], at);
      const worker = string(action.worker, 160, at + '.worker');
      const panel = action.panel === undefined ? undefined : string(action.panel, 160, at + '.panel');
      const reviewType = action.reviewType === undefined ? undefined : string(action.reviewType, 160, at + '.reviewType');
      requirePlugin(manifest.components.pages.some(({ id }) => id === component.id), 'invalid-package', `${at}: only pages can have actions`);
      requirePlugin(manifest.permissions.workers.includes(worker), 'invalid-package', `${at}.worker must be listed in permissions.workers`);
      requirePlugin(panel === undefined || manifest.components.panels.some(({ id }) => id === panel), 'invalid-package',
        `${at}.panel must name a declared panel`);
      requirePlugin(reviewType === undefined || manifest.components.reviewTypes.some(({ id }) => id === reviewType), 'invalid-package',
        `${at}.reviewType must name a declared review type`);
      return { worker, labelKey: messageKey(action.labelKey, at + '.labelKey'), panel, reviewType };
    }, 8, where + ' actions');
    const catalogs = locales.map((language) => object(json(component.strings[language]),
      [...new Set([component.titleKey, ...keys, ...actions.map(({ labelKey }) => labelKey)])], [],
      `${component.strings[language]} (must contain exactly the view's keys)`));
    const label = (key: string): Localized => ({ 'zh-TW': string(catalogs[0][key], 2000, `zh-TW ${key}`),
      en: string(catalogs[1][key], 2000, `en ${key}`) });
    views.push({ id: component.id, title: label(component.titleKey), paragraphs: keys.map(label),
      ...(settings && { settings }),
      ...(actions.length ? { actions: actions.map(({ labelKey, ...action }) => ({ ...action, label: label(labelKey) })) } : {}) });
  }
  for (const component of [...manifest.components.dataSchemas, ...manifest.components.skills, ...manifest.components.workflows]) {
    const value = json(component.entry);
    requirePlugin(value && typeof value === 'object' && !Array.isArray(value), 'invalid-package', `${component.entry} must be a JSON object`);
  }
  return views;
}

const nativeExtension = /\.(?:pyd|dll|exe|com|sys|ocx|so|dylib|whl|pyc|pth|zip)$/i;

export function verifyPackage(bytes: Buffer) {
  const entries = readArchive(bytes);
  const raw = entries.get('manifest.json');
  requirePlugin(raw, 'invalid-package', 'the archive has no manifest.json');
  const manifest = parseManifest(raw);
  // manifest.sig is a reserved optional ZIP member with no effect on v1 admission.
  requirePlugin(entries.size === manifest.files.length + 1 + Number(entries.has('manifest.sig')), 'invalid-package',
    'the archive entries differ from the manifest files list');
  for (const file of manifest.files) {
    const data = entries.get('payload/' + file.path);
    requirePlugin(data?.length === file.size && sha256(data) === file.sha256, 'digest-mismatch',
      `payload/${file.path} differs from its manifest size or SHA-256`);
    if (manifest.components.pythonWorkers.length) {
      requirePlugin(!nativeExtension.test(file.path) &&
        !(data[0] === 0x4d && data[1] === 0x5a && data.length >= 64 &&
          data.readUInt32LE(60) <= data.length - 4 && data.readUInt32LE(data.readUInt32LE(60)) === 0x4550),
      'invalid-package', `payload/${file.path}: packages with Python workers cannot ship native, compiled or archive files`);
    }
  }
  const views = readViews(manifest, entries);
  return { manifest, digest: sha256(bytes), views, bytes, payload: entries };
}

export type VerifiedPlugin = ReturnType<typeof verifyPackage>;
