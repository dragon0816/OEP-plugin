import assert from 'node:assert/strict';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import test from 'node:test';
import { run } from '../src/cli.ts';
import { packPlugin, SourceError } from '../src/pack.ts';
import { sha256, verifyPackage } from '../src/parser.ts';
import { readArchive } from '../src/zip.ts';
import { cleanup, copyTemplate, templates } from './helpers.ts';

function capture() {
  const lines = { out: [] as string[], err: [] as string[] };
  return { lines, io: { out: (line: string) => lines.out.push(line), err: (line: string) => lines.err.push(line) } };
}

// Recorded with the OEP host packer for these exact SDK template sources.
const hostDigests = {
  hello: '2e2e2167ea63d6bdc17c1474d784e037e28da22d530bb3bf792807e4f2c2f297',
  knowledge: '8dcecdf670a60e890ef69fdf4d69c8c7d678be365ee8e2cdb1931808d6c30b9a',
};

for (const name of ['hello', 'knowledge'] as const) {
  test(`${name} template packs deterministically with fingerprints for every payload file`, () => {
    const first = packPlugin(templates[name]);
    const second = packPlugin(templates[name]);
    assert.equal(first.digest, second.digest);
    assert.equal(first.digest, hostDigests[name]);
    assert.ok(first.bytes.equals(second.bytes));
    const entries = readArchive(first.bytes);
    assert.deepEqual([...entries.keys()].at(-1), 'manifest.json');
    for (const file of first.manifest.files) {
      const bytes = readFileSync(join(templates[name], 'payload', ...file.path.split('/')));
      assert.equal(file.size, bytes.length);
      assert.equal(file.sha256, sha256(bytes));
      assert.ok(entries.get('payload/' + file.path)!.equals(bytes));
    }
    // The packed manifest is the source manifest plus the generated files list.
    const packed = JSON.parse(entries.get('manifest.json')!.toString('utf8'));
    const source = JSON.parse(readFileSync(join(templates[name], 'manifest.json'), 'utf8'));
    assert.deepEqual(packed, { ...source, files: first.manifest.files });
    assert.equal(verifyPackage(first.bytes).digest, first.digest);
  });
}

test('pack writes an unsigned development package once and refuses to overwrite it', () => {
  const root = copyTemplate('hello');
  try {
    const output = join(root, 'out', 'hello.oepplugin');
    const { lines, io } = capture();
    assert.equal(run(['pack', root, output], io), 0, lines.err.join('\n'));
    assert.match(lines.out.join('\n'), /SHA-256 [a-f\d]{64}/);
    assert.ok(existsSync(output));
    const again = capture();
    assert.equal(run(['pack', root, output], again.io), 1);
    assert.match(again.lines.err.join('\n'), /already exists/);
  } finally { cleanup(root); }
});

test('validate prints the permissions and events and writes nothing', () => {
  const { lines, io } = capture();
  assert.equal(run(['validate', templates.knowledge], io), 0, lines.err.join('\n'));
  assert.match(lines.out[0], /^Valid: example\.glossary 1\.0\.0/);
  assert.match(lines.out.join('\n'), /sources approved-sources/);
  assert.match(lines.out.join('\n'), /Event example\.glossary\.proposed \(normal\) -> owner/);
});

test('usage errors exit with code 2', () => {
  for (const args of [[], ['validate'], ['pack', 'x', 'out.zip'], ['validate', 'x', 'y.oepplugin'], ['publish', 'x']]) {
    const { io } = capture();
    assert.equal(run(args, io), 2, args.join(' '));
  }
});

test('a source manifest with a files list is refused', () => {
  const root = copyTemplate('hello', (manifest) => { manifest.files = []; });
  try { assert.throws(() => packPlugin(root), SourceError); } finally { cleanup(root); }
});

test('compiled Python in a worker package fails with a hint', () => {
  const root = copyTemplate('hello', undefined, { 'payload/greet.cpython-312.pyc': 'x' });
  try {
    const { lines, io } = capture();
    assert.equal(run(['validate', root], io), 1);
    assert.match(lines.err.join('\n'), /-B/);
  } finally { cleanup(root); }
});

test('a payload path the host refuses is reported before packing', () => {
  const root = copyTemplate('hello');
  try {
    writeFileSync(join(root, 'payload', 'bad name.txt'), 'x');
    assert.throws(() => packPlugin(root), /not an allowed payload path/);
  } finally { cleanup(root); }
});
