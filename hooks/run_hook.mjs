#!/usr/bin/env node
// PM-OS 零依赖跨平台 Hook 启动器（自动跳过 Windows WindowsApps\python3.exe 商店空壳）
import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const pluginRoot = path.resolve(__dirname, '..');
const hookRel = process.argv[2];

if (!hookRel || !/^hooks\/[A-Za-z0-9_]+\.py$/.test(hookRel)) {
  process.stdout.write('{}\n');
  process.exit(0);
}

const scriptPath = path.join(pluginRoot, hookRel);
if (!existsSync(scriptPath)) {
  process.stdout.write('{}\n');
  process.exit(0);
}

let stdinData = '';
if (!process.stdin.isTTY) {
  try {
    const { readFileSync } = await import('node:fs');
    stdinData = readFileSync(0, 'utf8');
  } catch {
    stdinData = '';
  }
}

const candidates = process.platform === 'win32'
  ? [['py', ['-3']], ['python', []], ['python3', []]]
  : [['python3', []], ['python', []]];

for (const [cmd, prefix] of candidates) {
  try {
    const probe = spawnSync(cmd, [...prefix, '-c', 'import sys;print(sys.executable)'], {
      encoding: 'utf8',
      timeout: 3000,
      windowsHide: true,
    });
    if (probe.status !== 0) continue;
    const exe = (probe.stdout || '').trim();
    if (process.platform === 'win32' && /WindowsApps/i.test(exe)) continue;

    const res = spawnSync(cmd, [...prefix, scriptPath, ...process.argv.slice(3)], {
      input: stdinData,
      stdio: ['pipe', 'inherit', 'inherit'],
      timeout: 15000,
      windowsHide: true,
    });
    process.exit(res.status ?? 0);
  } catch {
    continue;
  }
}
process.stdout.write('{}\n');
process.exit(0);
