const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('mln', {
  pickDirectory: () => ipcRenderer.invoke('pick-directory'),
  openExternal: (url) => ipcRenderer.invoke('open-external', url),
  backendPort: () => 8765
});
