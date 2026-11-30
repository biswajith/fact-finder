import { defineConfig } from '@playwright/test';

// The tests run against the real API and the built frontend (`npm run build` first), over a scratch copy of the golden
// Durham bid, with scripted models and no API key. The port is the tests' own; 8765 is for a real server.
const PORT = 8797;

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.spec.ts',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list']],
  use: { baseURL: `http://127.0.0.1:${PORT}`, trace: 'retain-on-failure' },
  webServer: {
    command: `env -u OPENAI_API_KEY uv run --project .. python e2e/server.py --port ${PORT} --root e2e/.scratch`,
    url: `http://127.0.0.1:${PORT}/api/status`,
    reuseExistingServer: false,
    timeout: 60_000,
    stdout: 'pipe',
    stderr: 'pipe',
  },
});
