import { randomUUID } from 'node:crypto';
import { readFileSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';

function writeText(path, text) {
  const temporary = join(dirname(path), `.editor-save-${randomUUID()}`);
  try {
    writeFileSync(temporary, text, { encoding: 'utf8', flag: 'wx' });
    renameSync(temporary, path);
  } finally {
    rmSync(temporary, { force: true });
  }
}

export function openFile(path) {
  return {
    read() { return readFileSync(path, 'utf8'); },
    write(text) { writeText(path, text); },
  };
}
