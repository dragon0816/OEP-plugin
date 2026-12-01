// Packs a plugin source folder into an `.oepplugin` archive.
// Byte-for-byte the same archive as OEP `scripts/plugins/package.mjs`: payload files in sorted
// directory order, then manifest.json with the generated `files` list, stored (level 0) with a fixed timestamp.
import { lstatSync, readdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { zipSync } from 'fflate';
import { archiveLimit, entryLimit, fileLimit, manifestLimit } from './limits.ts';
import { sha256, strictJSON, verifyPackage } from './parser.ts';
import { payloadPath, PluginError } from './zip.ts';
import type { FileEntry } from './manifest.ts';

export class SourceError extends Error {}

function readRegularFile(path: string, limit: number, label: string) {
  let info;
  try { info = lstatSync(path); } catch { throw new SourceError(`${label} is missing`); }
  if (info.isSymbolicLink() || !info.isFile()) throw new SourceError(`${label} must be a regular file, not a link or folder`);
  if (info.nlink !== 1) throw new SourceError(`${label} is a hard link; copy it instead`);
  if (info.size > limit) throw new SourceError(`${label} exceeds ${limit} bytes`);
  return readFileSync(path);
}

function checkFolder(path: string, label: string) {
  let info;
  try { info = lstatSync(path); } catch { throw new SourceError(`${label} is missing`); }
  if (info.isSymbolicLink() || !info.isDirectory()) throw new SourceError(`${label} must be a real folder, not a link or junction`);
}

/** Reads a source folder (manifest.json without `files`, plus payload/) and returns the archive entries. */
export function collectSource(input: string) {
  const root = resolve(input);
  checkFolder(root, 'The plugin folder');
  const manifest = strictJSON(readRegularFile(join(root, 'manifest.json'), manifestLimit, 'manifest.json'), 'manifest.json');
  if (!manifest || typeof manifest !== 'object' || Array.isArray(manifest)) throw new SourceError('manifest.json must be a JSON object');
  if (Object.hasOwn(manifest, 'files')) throw new SourceError('Remove the "files" field from manifest.json; the packer generates it');
  const files: FileEntry[] = [];
  const archive: Record<string, Uint8Array> = {};
  let total = 0;
  function addPayload(parts: string[]) {
    const directory = join(root, 'payload', ...parts);
    checkFolder(directory, 'payload/' + parts.join('/'));
    const entries = readdirSync(directory, { withFileTypes: true }).sort((a, b) => a.name < b.name ? -1 : a.name > b.name ? 1 : 0);
    for (const entry of entries) {
      const path = [...parts, entry.name].join('/');
      if (!payloadPath(path)) throw new SourceError(`payload/${path} is not an allowed payload path (ASCII letters, digits, ".", "_", "-"; no reserved Windows names)`);
      if (entry.isDirectory()) addPayload([...parts, entry.name]);
      else {
        if (!entry.isFile()) throw new SourceError(`payload/${path} must be a regular file`);
        if (files.length >= entryLimit - 2) throw new SourceError(`A package holds at most ${entryLimit - 2} payload files`);
        const data = readRegularFile(join(directory, entry.name), fileLimit, 'payload/' + path);
        total += data.length;
        if (total > archiveLimit) throw new SourceError('The payload exceeds the 16 MiB package limit');
        files.push({ path, size: data.length, sha256: sha256(data) });
        archive['payload/' + path] = data;
      }
    }
  }
  let hasPayload = true;
  try { lstatSync(join(root, 'payload')); } catch { hasPayload = false; }
  if (hasPayload) addPayload([]);
  const packed = { ...(manifest as Record<string, unknown>), files };
  archive['manifest.json'] = Buffer.from(JSON.stringify(packed, null, 2) + '\n');
  return { manifest: packed, files, archive };
}

/** Packs and verifies a plugin folder with the host-parity parser. Throws SourceError or PluginError. */
export function packPlugin(input: string) {
  const { archive } = collectSource(input);
  const bytes = Buffer.from(zipSync(archive, { level: 0, mtime: new Date(2000, 0, 1) }));
  return verifyPackage(bytes);
}

/** Explains a failure in one line for the CLI. */
export function describeFailure(error: unknown) {
  if (error instanceof SourceError) return error.message;
  if (error instanceof PluginError) {
    const hint = /\.pyc|native, compiled/.test(error.reason ?? '') ?
      ' Delete payload/**/__pycache__ and run Python tests with -B (or PYTHONDONTWRITEBYTECODE=1).' : '';
    return `${error.reason ?? 'The package does not meet the host rules'} (${error.code}).${hint}`;
  }
  return error instanceof Error ? error.message : String(error);
}
