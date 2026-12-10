import { spawn } from 'node:child_process';
import { root, python, localEnv } from './local-config.mjs';
const child = spawn(python, ['-X', 'utf8', '-m', 'app.research_cli', ...process.argv.slice(2)], {
  cwd: root,
  env: { ...localEnv(), OMP_NUM_THREADS: '2', OPENBLAS_NUM_THREADS: '2' },
  stdio: 'inherit',
  windowsHide: true,
});
child.on('error', (e) => {
  console.error(e.message);
  process.exitCode = 1;
});
child.on('exit', (code) => {
  process.exitCode = code ?? 1;
});
