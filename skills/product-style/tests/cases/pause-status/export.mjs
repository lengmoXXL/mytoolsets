import { emitKeypressEvents } from 'node:readline';

const { stdin } = process;
const total = 18;
let paused = false;
let transferred = 4;

function show() {
  console.clear();
  const filled = Math.floor(transferred * 10 / total);
  const progress = `[${'#'.repeat(filled)}${'-'.repeat(10 - filled)}]`;
  const actions = paused ? '[c] Continue   [d] Discard' : '[p] Pause';
  console.log(`${paused ? 'Paused  ' : ''}report.zip → Exports`);
  console.log(`${progress} ${transferred} / ${total} MiB   ${actions}`);
}

function finish(result) {
  clearInterval(timer);
  if (stdin.isTTY) stdin.setRawMode(false);
  stdin.destroy();
  if (result) {
    console.clear();
    console.log(`report.zip → Exports   ${result}`);
  }
}

show();
const timer = setInterval(() => {
  if (paused) return;
  transferred++;
  if (transferred === total) {
    finish('Done');
  } else {
    show();
  }
}, 800);

emitKeypressEvents(stdin);
if (stdin.isTTY) stdin.setRawMode(true);
stdin.on('keypress', (character, key) => {
  if (stdin.destroyed) return;
  if (key.ctrl && key.name === 'c') {
    process.exitCode = 130;
    finish();
  } else if (character === (paused ? 'c' : 'p')) {
    paused = !paused;
    show();
  } else if (paused && character === 'd') {
    finish('Discarded');
  }
});
stdin.on('end', () => finish());
