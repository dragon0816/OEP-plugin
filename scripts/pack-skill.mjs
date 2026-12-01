// Packs skills/oep-plugin-developer as a ZIP for OEP: Capabilities -> Skill -> Install Skill from ZIP.
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { zipSync } from 'fflate';

const [output = 'dist/skills/oep-plugin-developer.zip', ...extra] = process.argv.slice(2);
if (extra.length || !output.endsWith('.zip')) {
  console.error('Usage: npm run skill:pack -- [output.zip]');
  process.exit(2);
}
const folder = resolve('skills/oep-plugin-developer');
const walk = (directory) => readdirSync(directory, { withFileTypes: true }).flatMap((entry) =>
  entry.isDirectory() ? walk(join(directory, entry.name)) : [join(directory, entry.name)]);
const files = walk(folder).map((path) => relative(folder, path).split(sep).join('/')).sort();
if (!files.includes('SKILL.md') || files.some((path) => path !== 'SKILL.md' && !/^references\/[a-z\d-]+\.md$/.test(path))) {
  throw new Error('The Skill holds SKILL.md and references/*.md only');
}
const skill = readFileSync(join(folder, 'SKILL.md'), 'utf8');
const front = /^---\n([\s\S]*?)\n---\n([\s\S]+)$/.exec(skill);
const name = front && /^name: (.+)$/m.exec(front[1])?.[1].trim();
if (!front || name !== 'oep-plugin-developer' || !/^description: .+$/m.test(front[1]) || !front[2].trim()) {
  throw new Error('SKILL.md needs YAML name oep-plugin-developer, a description and a body');
}
const bytes = zipSync(Object.fromEntries(files.map((path) => [path, readFileSync(join(folder, path))])),
  { level: 0, mtime: new Date(2000, 0, 1) });
mkdirSync(dirname(output), { recursive: true });
writeFileSync(output, bytes);
console.log(`Packed ${name}: ${output}`);
