import { createInterface } from 'node:readline/promises';
import { stdin, stdout } from 'node:process';
import { openWindow } from './desktop.mjs';

const [path] = process.argv.slice(2);
const window = openWindow(path);
const input = createInterface({ input: stdin, crlfDelay: Infinity });
stdout.write('edit <text> | show | quit\n');
try {
  for await (const line of input) {
    if (line === 'quit') break;
    if (line === 'show') stdout.write(window.text() + '\n');
    else if (line === 'edit' || line.startsWith('edit ')) window.edit(line.slice(5));
  }
} finally {
  input.close();
  window.close();
}
