// Repository hygiene: no byte order mark, LF endings, final newline, no trailing whitespace, parseable JSON and JavaScript.
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';

const files = execFileSync('git', ['ls-files', '-z', '--cached', '--others', '--exclude-standard'], { encoding: 'utf8' })
  .split('\0').filter(Boolean);
const supported = /\.(?:js|mjs|ts|py|json|yml|md|txt|html|css)$/;
let checked = 0;
for (const file of files.filter((name) => supported.test(name))) {
  let source;
  try { source = readFileSync(file, 'utf8'); } catch { continue; }
  const problems = [];
  if (source.charCodeAt(0) === 0xfeff) problems.push('byte order mark');
  if (source.length && !source.endsWith('\n')) problems.push('missing final newline');
  if (source.includes('\r\n')) problems.push('CRLF line endings');
  if (!file.endsWith('.md') && /[\t ]$/m.test(source)) problems.push('trailing whitespace');
  if (file.endsWith('.json')) {
    try { JSON.parse(source); } catch { problems.push('invalid JSON'); }
  }
  if (/\.m?js$/.test(file)) {
    try { execFileSync(process.execPath, ['--check', file], { stdio: 'pipe' }); } catch { problems.push('syntax error'); }
  }
  for (const problem of problems) {
    console.error(`${file}: ${problem}`);
    process.exitCode = 1;
  }
  checked++;
}
console.log(`Checked ${checked} files.`);
