const { contextBridge, ipcRenderer } = require('electron');

let cachedPort = null;
let cachedToken = null;

contextBridge.exposeInMainWorld('mln', {
  pickDirectory: () => ipcRenderer.invoke('pick-directory'),
  openExternal: (url) => ipcRenderer.invoke('open-external', url),
  openLogDir: () => ipcRenderer.invoke('open-log-dir'),
  exportCookies: (platform) => ipcRenderer.invoke('export-cookies', platform),
  backendPort: async () => {
    if (cachedPort === null) cachedPort = await ipcRenderer.invoke('backend-port');
    return cachedPort;
  },
  apiToken: async () => {
    if (cachedToken === null) cachedToken = await ipcRenderer.invoke('api-token');
    return cachedToken;
  }
});
