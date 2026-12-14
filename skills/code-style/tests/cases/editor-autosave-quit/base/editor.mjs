const saveDelay = 500;

export function mountEditor(file) {
  let text = file.read();
  let timer;
  return {
    edit(next) {
      text = next;
      clearTimeout(timer);
      timer = setTimeout(() => {
        timer = undefined;
        try {
          file.write(text);
        } catch {
          console.error('Autosave failed. Edit again to retry.');
        }
      }, saveDelay);
    },
    text: () => text,
    dispose() { clearTimeout(timer); },
  };
}
