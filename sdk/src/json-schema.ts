// A small JSON Schema (2020-12) checker for the keywords manifest.schema.json uses.
// It lets `oep-plugin validate` point at the exact field before the host-parity parser runs,
// and lets tests prove the schema and the parser agree, without a third-party validator.
import { readFileSync } from 'node:fs';

type Schema = Record<string, unknown>;
export interface SchemaIssue { path: string; message: string }

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

function typeOf(value: unknown) {
  if (value === null) return 'null';
  if (Array.isArray(value)) return 'array';
  if (typeof value === 'number') return Number.isInteger(value) ? 'integer' : 'number';
  return typeof value;
}

function canonical(value: unknown): string {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (isObject(value)) return '{' + Object.keys(value).sort().map((key) => JSON.stringify(key) + ':' + canonical(value[key])).join(',') + '}';
  return JSON.stringify(value);
}

export function checkSchema(root: Schema, value: unknown): SchemaIssue[] {
  const patterns = new Map<string, RegExp>();
  const regex = (source: string) => {
    let compiled = patterns.get(source);
    if (!compiled) patterns.set(source, compiled = new RegExp(source, 'u'));
    return compiled;
  };
  const resolve = (ref: string): Schema => {
    if (!ref.startsWith('#/')) throw new Error('Only local $ref values are supported');
    let node: unknown = root;
    for (const part of ref.slice(2).split('/')) node = (node as Record<string, unknown>)[part.replaceAll('~1', '/').replaceAll('~0', '~')];
    if (!isObject(node)) throw new Error('Unresolved $ref ' + ref);
    return node;
  };

  function visit(schema: Schema, data: unknown, path: string, issues: SchemaIssue[]) {
    const fail = (message: string) => issues.push({ path: path || '/', message });
    if (typeof schema.$ref === 'string') visit(resolve(schema.$ref), data, path, issues);
    if ('const' in schema && canonical(schema.const) !== canonical(data)) fail(`must be ${JSON.stringify(schema.const)}`);
    if (Array.isArray(schema.enum) && !schema.enum.some((item) => canonical(item) === canonical(data))) {
      fail(`must be one of ${schema.enum.map((item) => JSON.stringify(item)).join(', ')}`);
    }
    if (typeof schema.type === 'string') {
      const actual = typeOf(data);
      if (!(actual === schema.type || schema.type === 'number' && actual === 'integer')) {
        fail(`must be ${schema.type === 'integer' ? 'an integer' : schema.type === 'object' || schema.type === 'array' ? 'an ' + schema.type : 'a ' + schema.type}`);
        return;
      }
    }
    if (typeof data === 'string') {
      const length = [...data].length;
      if (typeof schema.minLength === 'number' && length < schema.minLength) fail(`must have at least ${schema.minLength} characters`);
      if (typeof schema.maxLength === 'number' && length > schema.maxLength) fail(`must have at most ${schema.maxLength} characters`);
      if (typeof schema.pattern === 'string' && !regex(schema.pattern).test(data)) fail(`does not match ${schema.pattern}`);
    }
    if (typeof data === 'number') {
      if (typeof schema.minimum === 'number' && data < schema.minimum) fail(`must be at least ${schema.minimum}`);
      if (typeof schema.maximum === 'number' && data > schema.maximum) fail(`must be at most ${schema.maximum}`);
    }
    if (Array.isArray(data)) {
      if (typeof schema.minItems === 'number' && data.length < schema.minItems) fail(`must have at least ${schema.minItems} items`);
      if (typeof schema.maxItems === 'number' && data.length > schema.maxItems) fail(`must have at most ${schema.maxItems} items`);
      if (schema.uniqueItems === true && new Set(data.map(canonical)).size !== data.length) fail('must not repeat items');
      if (isObject(schema.items)) data.forEach((item, index) => visit(schema.items as Schema, item, `${path}/${index}`, issues));
    }
    if (isObject(data)) {
      const properties = isObject(schema.properties) ? schema.properties : {};
      if (Array.isArray(schema.required)) {
        for (const key of schema.required as string[]) if (!Object.hasOwn(data, key)) fail(`is missing "${key}"`);
      }
      for (const [key, item] of Object.entries(data)) {
        const pointer = `${path}/${key.replaceAll('~', '~0').replaceAll('/', '~1')}`;
        if (Object.hasOwn(properties, key)) visit(properties[key] as Schema, item, pointer, issues);
        else if (schema.additionalProperties === false) issues.push({ path: pointer, message: 'is not an allowed field' });
      }
    }
    if (Array.isArray(schema.allOf)) for (const part of schema.allOf as Schema[]) visit(part, data, path, issues);
    if (Array.isArray(schema.oneOf)) {
      const results = (schema.oneOf as Schema[]).map((part) => { const found: SchemaIssue[] = []; visit(part, data, path, found); return found; });
      const passing = results.filter((found) => !found.length).length;
      if (passing !== 1) {
        // Report the closest alternative so the message names a field instead of "no match".
        const closest = results.reduce((best, found) => found.length < best.length ? found : best);
        if (passing === 0) issues.push(...closest);
        else fail('matches more than one allowed form');
      }
    }
  }

  const issues: SchemaIssue[] = [];
  visit(root, value, '', issues);
  return issues;
}

let manifestSchema: Schema | undefined;
/** The bundled oep.plugin/v1 manifest schema. */
export function loadManifestSchema(): Schema {
  manifestSchema ??= JSON.parse(readFileSync(new URL('../schema/manifest.schema.json', import.meta.url), 'utf8')) as Schema;
  return manifestSchema;
}

/** Checks a source or packed manifest object against the bundled schema. */
export function checkManifestSchema(manifest: unknown) {
  return checkSchema(loadManifestSchema(), manifest);
}
