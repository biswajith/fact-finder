// Finds dependencies the bundle does not use (and imports it has no dependency for). depcheck is installed in a folder under the
// temp directory (kept between runs), like the linter, so this package carries no tool it does not build with.
// The ESLint plugins named in .depcheckrc.json live in the linter's own folder (scripts/lint.mjs), not here.
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

const here = resolve(import.meta.dirname, '..');
const tools = join(tmpdir(), 'fact-extractor-depcheck');

mkdirSync(tools, { recursive: true });
if (!existsSync(join(tools, 'node_modules', 'depcheck'))) {
  writeFileSync(join(tools, 'package.json'), '{"name":"fact-extractor-depcheck","private":true}\n');
  execFileSync('npm', ['install', '--no-audit', '--no-fund', 'depcheck@1.4.7'], { cwd: tools, stdio: 'inherit' });
}
try {
  execFileSync(process.execPath, [join(tools, 'node_modules', 'depcheck', 'bin', 'depcheck.js'), here], { stdio: 'inherit' });
} catch {
  process.exit(1);
}
