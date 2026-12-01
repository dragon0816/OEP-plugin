import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import test from 'node:test';
import semver from 'semver';
import { packPlugin } from '../sdk/src/pack.ts';
import { hostCompatibility } from '../sdk/src/version.ts';
import { repo } from '../sdk/test/helpers.ts';

const python = ['python', 'python3', 'py'].find((command) =>
  spawnSync(command, ['-c', 'import sys; assert sys.version_info >= (3, 12)'], { stdio: 'ignore' }).status === 0);

const pluginsRoot = join(repo, 'plugins');
const plugins = readdirSync(pluginsRoot, { withFileTypes: true })
  .filter((entry) => entry.isDirectory() && existsSync(join(pluginsRoot, entry.name, 'manifest.json')))
  .map((entry) => entry.name);

test('the plugins folder has plugins to check', () => {
  assert.ok(plugins.includes('knowledge-dashboard'));
});

for (const name of plugins) {
  const root = join(pluginsRoot, name);

  test(`${name} packs with the host rules and uses its own namespace`, () => {
    const { manifest } = packPlugin(root);
    assert.doesNotMatch(manifest.id, /^(?:example|oep)\./);
    assert.ok(semver.subset(manifest.oepCompatibility, hostCompatibility));
    assert.deepEqual(manifest.components.skills, []);
    assert.deepEqual(manifest.components.workflows, []);
  });

  test(`${name} Python tests pass with the SDK fake host`, { skip: !python && 'Python 3.12 is not available' }, () => {
    if (!existsSync(join(root, 'tests'))) return;
    const result = spawnSync(python!, ['-B', '-m', 'unittest', 'discover', '-s', join(root, 'tests')], {
      cwd: repo, encoding: 'utf8', env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' },
    });
    assert.equal(result.status, 0, result.stderr);
    assert.match(result.stderr, /\nOK/);
    assert.ok(!existsSync(join(root, 'payload', '__pycache__')));
    packPlugin(root);
  });
}
