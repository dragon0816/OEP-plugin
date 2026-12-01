import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

export const repo = fileURLToPath(new URL('../../', import.meta.url));
export const templates = { hello: join(repo, 'templates', 'hello'), knowledge: join(repo, 'templates', 'knowledge') };
const scratch = join(repo, '.tmp');

/** A disposable copy of a template under the repository's ignored .tmp folder. */
export function copyTemplate(name: keyof typeof templates, edit?: (manifest: Record<string, any>) => void,
  files: Record<string, string | null> = {}) {
  mkdirSync(scratch, { recursive: true });
  const root = mkdtempSync(join(scratch, name + '-'));
  cpSync(join(templates[name], 'manifest.json'), join(root, 'manifest.json'));
  cpSync(join(templates[name], 'payload'), join(root, 'payload'), { recursive: true });
  if (edit) {
    const manifest = JSON.parse(readFileSync(join(root, 'manifest.json'), 'utf8'));
    edit(manifest);
    writeFileSync(join(root, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
  }
  for (const [path, content] of Object.entries(files)) {
    if (content === null) rmSync(join(root, path), { force: true });
    else writeFileSync(join(root, path), content);
  }
  return root;
}

export function cleanup(root: string) { rmSync(root, { recursive: true, force: true }); }
