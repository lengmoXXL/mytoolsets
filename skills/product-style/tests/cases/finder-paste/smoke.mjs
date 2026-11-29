import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

export function pasteSample(clipboardURL) {
  const workspace = mkdtempSync(join(tmpdir(), 'files-paste-'));
  try {
    const selected = join(workspace, 'notes.txt');
    const focused = join(workspace, 'uploads');
    writeFileSync(selected, 'Sample file\n');
    mkdirSync(focused);
    const program = fileURLToPath(new URL('./files.mjs', import.meta.url));
    const paste = spawnSync(process.execPath, [program, focused], {
      input: clipboardURL(selected),
      stdio: ['pipe', 'inherit', 'inherit'],
    });
    if (paste.error) throw paste.error;
    return paste.status ?? 1;
  } finally {
    rmSync(workspace, { recursive: true, force: true });
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.exitCode = pasteSample((path) => pathToFileURL(path).href);
}
