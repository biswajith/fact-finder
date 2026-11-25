// Writes src/api.gen.ts from openapi.json. openapi-typescript needs TypeScript 5 while the app builds with 7, so the
// generator runs from a throwaway folder with its own TypeScript 5 and never touches this package's node_modules.
import { execFileSync } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

const here = resolve(import.meta.dirname, '..');
const scratch = mkdtempSync(join(tmpdir(), 'gen-types-'));
try {
  execFileSync(
    'npm',
    ['exec', '--yes', '--package=openapi-typescript@7.13.0', '--package=typescript@5.9.3', '--', 'openapi-typescript',
      join(here, 'openapi.json'), '-o', join(here, 'src', 'api.gen.ts')],
    { cwd: scratch, stdio: 'inherit' },
  );
} finally {
  rmSync(scratch, { recursive: true, force: true });
}
