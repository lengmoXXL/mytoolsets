import { constants, copyFileSync, readFileSync, statSync } from 'node:fs';
import { basename, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const directory = process.argv[2];
if (!directory || directory === '--help') {
  console.log('Usage: node files.mjs <focused-folder> < clipboard-url');
  process.exit(directory ? 0 : 2);
}

try {
  const url = readFileSync(0, 'utf8').trim();
  if (!url) throw new Error('Copy one file');
  const source = fileURLToPath(url);
  if (!statSync(source).isFile()) throw new Error('Copy one file');
  const name = basename(source);
  copyFileSync(source, join(directory, name), constants.COPYFILE_EXCL);
  console.log(`Uploaded ${name}`);
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
