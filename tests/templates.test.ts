import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import test from 'node:test';
import semver from 'semver';
import { packPlugin } from '../sdk/src/pack.ts';
import { hostCompatibility } from '../sdk/src/version.ts';
import { repo, templates } from '../sdk/test/helpers.ts';

const python = ['python', 'python3', 'py'].find((command) =>
  spawnSync(command, ['-c', 'import sys; assert sys.version_info >= (3, 12)'], { stdio: 'ignore' }).status === 0);

function walk(root: string): string[] {
  return readdirSync(root, { withFileTypes: true }).flatMap((entry) =>
    entry.name === 'node_modules' || entry.name === '.git' || entry.name === '.tmp' || entry.name === 'dist' ? [] :
      entry.isDirectory() ? walk(join(root, entry.name)) : [join(root, entry.name)]);
}

for (const [name, root] of Object.entries(templates)) {
  test(`${name} template uses the example namespace and the SDK host compatibility`, () => {
    const { manifest } = packPlugin(root);
    assert.match(manifest.id, /^example\./);
    assert.equal(manifest.oepCompatibility, hostCompatibility);
    assert.ok(semver.subset(manifest.oepCompatibility, hostCompatibility));
    assert.deepEqual(manifest.components.skills, []);
    assert.deepEqual(manifest.components.workflows, []);
  });

  test(`${name} template worker unit tests pass with the SDK fake host`, { skip: !python && 'Python 3.12 is not available' }, () => {
    const result = spawnSync(python!, ['-B', '-m', 'unittest', 'discover', '-s', join(root, 'tests')], {
      cwd: repo, encoding: 'utf8', env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' },
    });
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stderr, /\nOK/);
    // Running tests must leave the payload packable (no __pycache__).
    assert.ok(!existsSync(join(root, 'payload', '__pycache__')));
    packPlugin(root);
  });
}

test('the repository contains only synthetic, public-safe examples', () => {
  const hosts = /\bhttps?:\/\/([a-z\d.-]+)/gi;
  // Public Cloudflare API and documentation hosts are allowed for the knowledge dashboard's deploy code and docs.
  const allowedHosts = new Set(['github.com', 'json-schema.org', 'example.invalid', 'nodejs.org', 'www.python.org',
    'api.cloudflare.com', 'developers.cloudflare.com']);
  const ipv4 = /\b(?:\d{1,3}\.){3}\d{1,3}\b/;
  for (const file of walk(repo)) {
    if (!/\.(?:md|json|ts|mjs|py|txt|yml|html|js|css)$/.test(file) || file.endsWith('package-lock.json')) continue;
    const text = readFileSync(file, 'utf8');
    const where = relative(repo, file);
    for (const [, host] of text.matchAll(hosts)) assert.ok(allowedHosts.has(host.toLowerCase()), `${where} links ${host}`);
    assert.doesNotMatch(text, ipv4, `${where} contains an IP address`);
    assert.doesNotMatch(text, /(?:api[_-]?key|secret|password|token)\s*[:=]\s*["'][^"']{8,}/i, `${where} looks like it holds a secret`);
  }
});

test('the developer Skill links only to files that exist', () => {
  const skill = join(repo, 'skills', 'oep-plugin-developer');
  for (const file of walk(skill).filter((path) => path.endsWith('.md'))) {
    for (const [, target] of readFileSync(file, 'utf8').matchAll(/\[[^\]\n]+\]\(([^)#\s{}"']+)(?:#[^)]*)?\)/g)) {
      if (/^[a-z]+:/i.test(target)) continue;
      assert.ok(existsSync(join(file, '..', target)), `${relative(repo, file)} links missing ${target}`);
    }
  }
});
