import { mountEditor } from './editor.mjs';
import { connectFile } from './sdk.mjs';

export function startCore(path) {
  const file = connectFile(path);
  const editor = mountEditor(file);
  return { edit: editor.edit, text: editor.text, dispose: editor.dispose };
}
