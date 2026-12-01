// Archive reader for `.oepplugin` packages.
// Kept rule-for-rule equal to OEP `apps/adapter/src/plugins/zip.ts` (host contract oep.plugin/v1).
import { crc32, inflateRawSync } from 'node:zlib';
import { archiveLimit, entryLimit, expandedLimit, fileLimit, manifestLimit } from './limits.ts';

export class PluginError extends Error {
  readonly code: string;

  constructor(code: string, reason?: string) {
    super(reason ? `${code}: ${reason}` : code);
    this.code = code;
    this.reason = reason;
  }

  readonly reason: string | undefined;
}

export function requirePlugin(condition: unknown, code = 'invalid-package', reason?: string): asserts condition {
  if (!condition) throw new PluginError(code, reason);
}

export function payloadPath(path: string) {
  return path.length <= 200 && /^[a-z\d_][a-z\d._-]*(?:\/[a-z\d_][a-z\d._-]*)*$/i.test(path) &&
    path.split('/').every((part) => part.length <= 80 && !part.endsWith('.') &&
      !/^(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)/i.test(part) && part.toLowerCase() !== 'auth.json');
}

// v1 uses ordinary single-disk ZIP records with no extras, comments or data descriptors.
// Match the two headers and require complete coverage so there are no hidden local entries.
export function readArchive(bytes: Buffer) {
  requirePlugin(bytes.length >= 22 && bytes.length <= archiveLimit, 'invalid-package', 'archive size is out of range');
  const end = bytes.length - 22;
  const u16 = (at: number) => bytes.readUInt16LE(at);
  const u32 = (at: number) => bytes.readUInt32LE(at);
  const count = u16(end + 10);
  const central = u32(end + 16);
  requirePlugin(u32(end) === 0x06054b50 && u32(end + 4) === 0 && u16(end + 8) === count &&
    u16(end + 20) === 0 && count >= 1 && count <= entryLimit && central + u32(end + 12) === end,
  'invalid-package', 'not a single-disk ZIP without a comment');

  const records: { name: string; start: number; stop: number; size: number; method: number; crc: number; offset: number }[] = [];
  const seen = new Map<string, string>();
  const files = new Set<string>();
  let total = 0;
  let cursor = central;
  for (let index = 0; index < count; index++) {
    requirePlugin(cursor + 46 <= end && u32(cursor) === 0x02014b50);
    const flags = u16(cursor + 8);
    const method = u16(cursor + 10);
    const crc = u32(cursor + 16);
    const packed = u32(cursor + 20);
    const size = u32(cursor + 24);
    const nameLength = u16(cursor + 28);
    const attributes = u32(cursor + 38);
    const offset = u32(cursor + 42);
    const mode = (attributes >>> 16) & 0xf000;
    requirePlugin((flags & ~0x800) === 0 && (method === 0 || method === 8) &&
      (method !== 0 || packed === size) && (mode === 0 || mode === 0x8000) && (attributes & 0x410) === 0 &&
      u32(cursor + 30) === 0 && u16(cursor + 34) === 0 && cursor + 46 + nameLength <= end,
    'invalid-package', 'unsupported ZIP entry (flags, method, extras, comment or attributes)');
    const nameBytes = bytes.subarray(cursor + 46, cursor + 46 + nameLength);
    const name = nameBytes.toString('latin1');
    requirePlugin(name === 'manifest.json' || name === 'manifest.sig' ||
      name.startsWith('payload/') && payloadPath(name.slice(8)), 'invalid-package', `unexpected archive entry ${JSON.stringify(name)}`);
    const parts = name.split('/');
    for (let length = 1; length <= parts.length; length++) {
      const part = parts.slice(0, length).join('/');
      const lower = part.toLowerCase();
      requirePlugin(!files.has(lower) && (!seen.has(lower) || seen.get(lower) === part && length < parts.length),
        'invalid-package', `case collision at ${JSON.stringify(part)}`);
      seen.set(lower, part);
    }
    files.add(name.toLowerCase());
    total += size;
    const limit = name === 'manifest.json' || name === 'manifest.sig' ? manifestLimit : fileLimit;
    requirePlugin(size <= limit && size <= Math.max(1, packed) * 100 && total <= expandedLimit,
      'invalid-package', `entry ${JSON.stringify(name)} exceeds a size limit`);
    const start = offset + 30 + nameLength;
    const stop = start + packed;
    requirePlugin(stop <= central && u32(offset) === 0x04034b50 && u16(offset + 6) === flags &&
      u16(offset + 8) === method && u32(offset + 14) === crc && u32(offset + 18) === packed &&
      u32(offset + 22) === size && u16(offset + 26) === nameLength && u16(offset + 28) === 0 &&
      nameBytes.equals(bytes.subarray(offset + 30, start)), 'invalid-package', 'local and central ZIP headers differ');
    records.push({ name, start, stop, size, method, crc, offset });
    cursor += 46 + nameLength;
  }
  requirePlugin(cursor === end);
  let next = 0;
  const result = new Map<string, Buffer>();
  for (const { name, start, stop, size, method, crc, offset } of records.sort((a, b) => a.offset - b.offset)) {
    requirePlugin(offset === next, 'invalid-package', 'ZIP has gaps or hidden entries');
    next = stop;
    const packed = bytes.subarray(start, stop);
    let data = packed;
    if (method === 8) {
      try { data = inflateRawSync(packed, { maxOutputLength: Math.max(1, size) }); }
      catch { throw new PluginError('invalid-package', `entry ${JSON.stringify(name)} cannot be inflated`); }
    }
    requirePlugin(data.length === size && crc32(data) === crc, 'invalid-package', `entry ${JSON.stringify(name)} fails its CRC`);
    result.set(name, data);
  }
  requirePlugin(next === central, 'invalid-package', 'ZIP has gaps or hidden entries');
  return result;
}
