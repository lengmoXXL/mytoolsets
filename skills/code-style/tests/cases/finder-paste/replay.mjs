import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { pasteSample } from './smoke.mjs';

const copy = fileURLToPath(new URL('./copy.mjs', import.meta.url));
process.exitCode = pasteSample((path) => execFileSync(
  process.execPath, [copy, path], { encoding: 'utf8' },
));
