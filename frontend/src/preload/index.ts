import { contextBridge, ipcRenderer } from 'electron'

export interface TerminalSessionSnapshot {
  sessionId: string
  cwd: string
  shell: string
  buffer: string
  hasExited: boolean
  exitCode: number | null
}

export interface TerminalDataEvent {
  sessionId: string
  data: string
}

export interface TerminalExitEvent {
  sessionId: string
  code: number | null
  signal: number | null
}

export interface TerminalErrorEvent {
  sessionId: string
  error: string
}

// Expose protected methods that allow the renderer process to use
// ipcRenderer without exposing the entire object
contextBridge.exposeInMainWorld('electron', {
  selectDirectory: () => ipcRenderer.invoke('select-directory'),
  getBackendUrl: () => ipcRenderer.invoke('get-backend-url'),
  createTerminalSession: (options?: { cwd?: string; shell?: string; cols?: number; rows?: number }) =>
    ipcRenderer.invoke('terminal-create-session', options),
  writeTerminal: (sessionId: string, data: string) =>
    ipcRenderer.invoke('terminal-write', { sessionId, data }),
  resizeTerminalSession: (sessionId: string, cols: number, rows: number) =>
    ipcRenderer.invoke('terminal-resize-session', { sessionId, cols, rows }),
  killTerminalSession: (sessionId: string) =>
    ipcRenderer.invoke('terminal-kill-session', sessionId),
  getTerminalSession: (sessionId: string) =>
    ipcRenderer.invoke('terminal-get-session', sessionId),
  onTerminalData: (callback: (event: TerminalDataEvent) => void) => {
    const listener = (_event: Electron.IpcRendererEvent, payload: TerminalDataEvent) => {
      callback(payload)
    }
    ipcRenderer.on('terminal:data', listener)
    return () => {
      ipcRenderer.removeListener('terminal:data', listener)
    }
  },
  onTerminalExit: (callback: (event: TerminalExitEvent) => void) => {
    const listener = (_event: Electron.IpcRendererEvent, payload: TerminalExitEvent) => {
      callback(payload)
    }
    ipcRenderer.on('terminal:exit', listener)
    return () => {
      ipcRenderer.removeListener('terminal:exit', listener)
    }
  },
  onTerminalError: (callback: (event: TerminalErrorEvent) => void) => {
    const listener = (_event: Electron.IpcRendererEvent, payload: TerminalErrorEvent) => {
      callback(payload)
    }
    ipcRenderer.on('terminal:error', listener)
    return () => {
      ipcRenderer.removeListener('terminal:error', listener)
    }
  },
})

// Type definitions for the exposed API
export interface IElectronAPI {
  selectDirectory: () => Promise<string | null>
  getBackendUrl: () => Promise<string>
  createTerminalSession: (options?: {
    cwd?: string
    shell?: string
    cols?: number
    rows?: number
  }) => Promise<TerminalSessionSnapshot>
  writeTerminal: (
    sessionId: string,
    data: string
  ) => Promise<{ ok: boolean; error?: string }>
  resizeTerminalSession: (
    sessionId: string,
    cols: number,
    rows: number
  ) => Promise<{ ok: boolean; error?: string }>
  killTerminalSession: (sessionId: string) => Promise<{ ok: boolean }>
  getTerminalSession: (sessionId: string) => Promise<TerminalSessionSnapshot | null>
  onTerminalData: (
    callback: (event: TerminalDataEvent) => void
  ) => () => void
  onTerminalExit: (
    callback: (event: TerminalExitEvent) => void
  ) => () => void
  onTerminalError: (
    callback: (event: TerminalErrorEvent) => void
  ) => () => void
}

declare global {
  interface Window {
    electron: IElectronAPI
  }
}
