#!/usr/bin/env node
// oep-plugin validate <dir> | pack <dir> [output.oepplugin] | info
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { checkManifestSchema } from './json-schema.ts';
import { collectSource, describeFailure, packPlugin } from './pack.ts';
import { contractVersion, hostCompatibility, hostFormat, sdkVersion } from './version.ts';
import semver from 'semver';

const usage = `Usage:
  oep-plugin validate <plugin-folder>
  oep-plugin pack <plugin-folder> [output.oepplugin]
  oep-plugin info

validate  checks manifest.json against the schema and the OEP host rules, then builds the archive in memory.
pack      writes an unsigned development package. Default: dist/<id>-<version>-unsigned-dev.oepplugin
          next to the current folder. An existing file is never overwritten.`;

export interface CliIO { out: (line: string) => void; err: (line: string) => void }

export function run(args: readonly string[], io: CliIO = { out: console.log, err: console.error }): number {
  const [command, input, output, ...extra] = args;
  if (command === 'info' && input === undefined) {
    io.out(`@oep/plugin-sdk ${sdkVersion}\nHost contract ${hostFormat} ${contractVersion}\nOEP host compatibility ${hostCompatibility}`);
    return 0;
  }
  if (!input || extra.length || (command !== 'validate' && command !== 'pack') ||
    (command === 'validate' && output !== undefined) || (output !== undefined && !output.endsWith('.oepplugin'))) {
    io.err(usage);
    return 2;
  }
  // Point at the exact field first; the host-parity parser then applies every rule.
  try {
    const { manifest } = collectSource(input);
    const issues = checkManifestSchema(manifest);
    if (issues.length) {
      io.err(`${input}: manifest.json does not match the oep.plugin/v1 schema`);
      for (const { path, message } of issues.slice(0, 20)) io.err(`  ${path} ${message}`);
      if (issues.length > 20) io.err(`  … and ${issues.length - 20} more`);
      return 1;
    }
  } catch (error) {
    io.err(`${input}: ${describeFailure(error)}`);
    return 1;
  }
  let verified;
  try { verified = packPlugin(input); } catch (error) {
    io.err(`${input}: ${describeFailure(error)}`);
    return 1;
  }
  const { manifest, digest, bytes, views } = verified;
  const range = manifest.oepCompatibility;
  if (!semver.intersects(range, hostCompatibility)) {
    io.err(`Warning: oepCompatibility "${range}" does not overlap the SDK host compatibility "${hostCompatibility}".`);
  }
  if (command === 'validate') {
    io.out(`Valid: ${manifest.id} ${manifest.version} (${hostFormat}, contract ${contractVersion}). ` +
      `${manifest.files.length} payload files, ${views.length} views, ${manifest.events.length} events. SHA-256 ${digest}`);
    const { operations, dataScope, modelBroker, sourceBroker } = manifest.permissions;
    io.out(`Permissions: operations [${operations.join(', ')}], data ${dataScope}, model ${modelBroker}, sources ${sourceBroker}`);
    for (const { type, importance, handler } of manifest.events) io.out(`Event ${type} (${importance}) -> ${handler.kind}`);
    return 0;
  }
  const target = resolve(output ?? join('dist', `${manifest.id}-${manifest.version}-unsigned-dev.oepplugin`));
  try {
    mkdirSync(dirname(target), { recursive: true });
    writeFileSync(target, bytes, { flag: 'wx' });
  } catch (error) {
    io.err((error as NodeJS.ErrnoException).code === 'EEXIST' ?
      `${target} already exists. Bump the version or choose another output path.` : `Cannot write ${target}`);
    return 1;
  }
  io.out(`Packed ${manifest.id} ${manifest.version}. SHA-256 ${digest}\nUnsigned development package: ${target}`);
  return 0;
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  process.exitCode = run(process.argv.slice(2));
}
