import initOcct from 'occt-import-js';
import wasmUrl from 'occt-import-js/dist/occt-import-js.wasm?url';

self.onmessage = async (event: MessageEvent<Uint8Array>) => {
  try {
    const occt = await initOcct({ locateFile: () => wasmUrl });
    const model = occt.ReadStepFile(event.data, null);
    self.postMessage({ model });
  } catch (error) {
    self.postMessage({ error: error instanceof Error ? error.message : 'STEP geometry could not be read.' });
  }
};
