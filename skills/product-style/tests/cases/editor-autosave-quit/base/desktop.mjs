import { startCore } from './core.mjs';

export function openWindow(path) {
  const core = startCore(path);
  return { edit: core.edit, text: core.text, close: core.dispose };
}
