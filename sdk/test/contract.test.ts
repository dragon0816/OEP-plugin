import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import test from 'node:test';
import semver from 'semver';
import { loadManifestSchema } from '../src/json-schema.ts';
import {
  categories, dataScopes, eventImportance, handlerKinds, intakeKinds, intakeSources, modelBrokers, operations, sourceBrokers,
} from '../src/manifest.ts';
import { credentialName, knowledgeBasePattern, networkHost } from '../src/parser.ts';
import { hostMethods, type HostMethod } from '../src/rpc.ts';
import { contractVersion, hostCompatibility, sdkVersion } from '../src/version.ts';
import { repo } from './helpers.ts';

const schema = loadManifestSchema() as Record<string, any>;
const sdkPackage = JSON.parse(readFileSync(join(repo, 'sdk', 'package.json'), 'utf8'));

test('versions agree across version.ts, package.json and the schema', () => {
  assert.equal(sdkPackage.version, sdkVersion);
  assert.deepEqual(sdkPackage.oep, { sdkVersion, contractVersion, hostCompatibility });
  assert.equal(schema['x-oep-contract-version'], contractVersion);
  assert.equal(schema['x-oep-host-compatibility'], hostCompatibility);
  assert.ok(semver.valid(sdkVersion) && semver.valid(contractVersion) && semver.validRange(hostCompatibility));
});

test('schema enums equal the parser constants', () => {
  const p = schema.properties;
  assert.deepEqual(p.category.enum, [...categories]);
  assert.deepEqual(p.permissions.properties.operations.items.enum, [...operations]);
  assert.deepEqual(p.permissions.properties.dataScope.enum, [...dataScopes]);
  assert.deepEqual(p.permissions.properties.modelBroker.enum, [...modelBrokers]);
  assert.deepEqual(p.permissions.properties.sourceBroker.enum, [...sourceBrokers]);
  assert.deepEqual(p.permissions.properties.intakeSources.items.enum, [...intakeSources]);
  assert.equal(p.permissions.properties.knowledgeBases.items.pattern, knowledgeBasePattern.source);
  assert.equal(p.permissions.properties.credentialNames.items.pattern, credentialName.source);
  assert.equal(p.permissions.properties.outboundHosts.items.pattern, networkHost.source);
  assert.deepEqual(p.events.items.properties.importance.enum, [...eventImportance]);
  assert.deepEqual(schema.$defs.handler.oneOf.map((form: any) => form.properties.kind.const), [...handlerKinds]);
  assert.deepEqual(schema.$defs.intakeRule.properties.match.properties.kinds.items.enum, [...intakeKinds]);
});

test('the RPC contract lists only generic methods with known callers', () => {
  const methods = Object.keys(hostMethods) as HostMethod[];
  assert.deepEqual(methods.sort(), [
    'components.list', 'data.read', 'data.write', 'drafts.create', 'event.post', 'jobs.cancel', 'jobs.start', 'jobs.status',
    'knowledge.cards.list', 'knowledge.editions.list', 'models.complete', 'network.request', 'progress.emit', 'publish.request',
    'reviews.propose', 'reviews.status', 'settings.read', 'settings.write', 'sources.list', 'sources.read', 'sources.reference', 'sources.url',
  ]);
  for (const method of methods) {
    assert.match(method, /^[a-z]+(?:\.[a-z]+)+$/);
    assert.ok(!method.startsWith('bi.') && !method.startsWith('intake.'), method);
    assert.ok(hostMethods[method].callers.length > 0);
    const operation = hostMethods[method].operation;
    if (operation) assert.ok(operations.includes(operation), method);
  }
});
