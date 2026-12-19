#!/usr/bin/env node
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fs.realpathSync(fileURLToPath(import.meta.url));
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, '..', '..');
const TUI_DIR = path.join(REPO_ROOT, 'tui');
const BIN_NAME = process.platform === 'win32' ? 'interleave-tui.exe' : 'interleave-tui';
const BIN_PATH = path.join(__dirname, BIN_NAME);

if (!fs.existsSync(BIN_PATH)) {
  const build = spawnSync('go', ['build', '-o', BIN_PATH, '.'], {
    cwd: TUI_DIR,
    stdio: 'inherit',
  });
  if (build.status !== 0) {
    process.stderr.write('interleave: failed to build terminal UI (requires Go).\n');
    process.exit(build.status || 1);
  }
}

const res = spawnSync(BIN_PATH, process.argv.slice(2), {
  stdio: 'inherit',
  env: process.env,
});
process.exit(res.status ?? 0);
