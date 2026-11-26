// Runs ESLint over the frontend. typescript-eslint needs TypeScript 5 and this package builds with 7, so the linter and its
// plugins are installed beside TypeScript 5 in a folder under the temp directory (kept between runs) and run from there.
import { execFileSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

const here = resolve(import.meta.dirname, '..');
const tools = join(tmpdir(), 'fact-extractor-lint');
const PACKAGES = ['eslint@9.39.1', '@eslint/js@9.39.1', 'typescript-eslint@8.74.0', 'typescript@5.9.3', 'eslint-plugin-react-hooks@7.1.1', 'globals@16.5.0'];

mkdirSync(tools, { recursive: true });
if (!existsSync(join(tools, 'node_modules', 'eslint'))) {
  writeFileSync(join(tools, 'package.json'), '{"name":"fact-extractor-lint","private":true,"type":"module"}\n');
  execFileSync('npm', ['install', '--no-audit', '--no-fund', ...PACKAGES], { cwd: tools, stdio: 'inherit' });
}
copyFileSync(join(here, 'eslint.config.mjs'), join(tools, 'eslint.config.mjs'));
try {
  execFileSync(process.execPath, [join(tools, 'node_modules', 'eslint', 'bin', 'eslint.js'), '--config', join(tools, 'eslint.config.mjs'), '--no-warn-ignored', ...process.argv.slice(2), 'src', 'e2e', 'playwright.config.ts'], { cwd: here, stdio: 'inherit' });
} catch {
  process.exit(1);
}
