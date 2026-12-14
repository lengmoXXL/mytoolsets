import { execFileSync } from 'node:child_process';
import { realpathSync } from 'node:fs';
import { basename, dirname, join } from 'node:path';

const selected = process.argv[2];
if (!selected || selected === '--help') {
  console.log('Usage: node copy.mjs <local-file>\nPrint the clipboard payload for the selected file.');
  process.exit(selected ? 0 : 2);
}

if (process.platform !== 'darwin') {
  console.error('Copying a selected file requires macOS');
  process.exit(2);
}

const copy = `
ObjC.import('Foundation');
function run([path]) {
  const url = $.NSURL.fileURLWithPath(path).fileReferenceURL;
  if (url.isNil()) throw Error('Could not copy the selected file');
  return ObjC.unwrap(url.absoluteString);
}
`;
const path = join(realpathSync.native(dirname(selected)), basename(selected));
process.stdout.write(execFileSync(
  '/usr/bin/osascript', ['-l', 'JavaScript', '-e', copy, path], { encoding: 'utf8' },
));
