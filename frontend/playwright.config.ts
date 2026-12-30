import os from 'node:os'
import path from 'node:path'
import { defineConfig, devices } from '@playwright/test'

// Pure, so the runner and every worker compute the same values. Playwright starts webServer entries before
// globalSetup, so the e2e world is seeded inside the backend's webServer command instead.
const E2E_DIR = path.join(os.tmpdir(), 'gt-e2e')
const PY = process.platform === 'win32' ? '..\\backend\\.venv\\Scripts\\python' : '../backend/.venv/bin/python'
process.env.GT_FIXTURE_GAME = path.join(E2E_DIR, 'game')
process.env.GT_FIXTURE_SCRIPTS = path.join(E2E_DIR, 'scripts')

export default defineConfig({
  testDir: 'e2e',
  fullyParallel: true, // nearly every test is in one file, which would otherwise run on one worker
  // Twice and three times the defaults: with the backend tests running beside it, pages took over 5 s to show their data.
  timeout: 60_000,
  expect: { timeout: 15_000 },
  webServer: [
    { command: `${PY} e2e/fake_openai.py`, url: 'http://127.0.0.1:8799/health' },
    {
      command: `${PY} e2e/seed.py "${E2E_DIR}" && ${PY} ../backend/main.py --no-browser`,
      url: 'http://127.0.0.1:8765/api/session', // a 401 counts as ready
      env: {
        GT_CONFIG_DIR: path.join(E2E_DIR, 'config'),
        GT_WORKSPACE: path.join(E2E_DIR, 'workspace'),
        PYTHON_KEYRING_BACKEND: 'keyring.backends.null.Keyring', // never the real OS keyring; no key means no auth header
      },
      reuseExistingServer: false,
    },
  ],
  use: { baseURL: 'http://127.0.0.1:8765' },
  projects: [
    { name: 'setup', testMatch: /\.setup\.ts$/, use: { ...devices['Desktop Chrome'] } },
    { name: 'chromium', dependencies: ['setup'], use: { ...devices['Desktop Chrome'] } },
  ],
})
