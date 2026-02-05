import { contextBridge, ipcRenderer } from 'electron'

// Expose protected methods that allow the renderer process to use
// ipcRenderer without exposing the entire object
contextBridge.exposeInMainWorld('electron', {
  selectDirectory: () => ipcRenderer.invoke('select-directory'),
  getBackendUrl: () => ipcRenderer.invoke('get-backend-url')
})

// Type definitions for the exposed API
export interface IElectronAPI {
  selectDirectory: () => Promise<string | null>
  getBackendUrl: () => Promise<string>
}

declare global {
  interface Window {
    electron: IElectronAPI
  }
}
