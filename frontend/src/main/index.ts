import { app, BrowserWindow, ipcMain, dialog } from 'electron'
import { join } from 'path'
import { spawn, ChildProcess } from 'child_process'
import { randomUUID } from 'crypto'
import { accessSync, chmodSync, constants as fsConstants, existsSync, statSync } from 'fs'
import path from 'path'
type PtyModule = typeof import('node-pty')

let mainWindow: BrowserWindow | null = null
let backendProcess: ChildProcess | null = null
const TERMINAL_BUFFER_LIMIT = 200_000
const DEFAULT_TERMINAL_COLS = 120
const DEFAULT_TERMINAL_ROWS = 30
const MIN_TERMINAL_COLS = 20
const MAX_TERMINAL_COLS = 400
const MIN_TERMINAL_ROWS = 8
const MAX_TERMINAL_ROWS = 200
let ptyModuleCache: PtyModule | null = null

interface TerminalSession {
  id: string
  process: import('node-pty').IPty
  cwd: string
  shell: string
  buffer: string
  hasExited: boolean
  exitCode: number | null
}

const terminalSessions = new Map<string, TerminalSession>()

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    webPreferences: {
      preload: join(__dirname, '../preload/index.js'),
      nodeIntegration: false,
      contextIsolation: true
    },
    titleBarStyle: 'hiddenInset',
    backgroundColor: '#0f172a'
  })

  // Load the renderer
  if (process.env.ELECTRON_RENDERER_URL) {
    mainWindow.loadURL(process.env.ELECTRON_RENDERER_URL)
  } else {
    mainWindow.loadFile(join(__dirname, '../renderer/index.html'))
  }

  // Open DevTools in development unless explicitly disabled for automation runs.
  if (
    process.env.NODE_ENV === 'development' &&
    process.env.ELECTRON_DISABLE_DEVTOOLS !== '1'
  ) {
    mainWindow.webContents.openDevTools()
  }
}

function startBackend(): void {
  // Find the backend directory
  const isDev = process.env.NODE_ENV === 'development'
  const backendPath = isDev
    ? path.join(__dirname, '../../../backend')
    : path.join(process.resourcesPath, 'backend')

  const pythonPath = isDev
    ? path.join(backendPath, '.venv/bin/python')
    : 'python3'

  console.log('Starting backend...')
  console.log('Backend path:', backendPath)
  console.log('Python path:', pythonPath)

  backendProcess = spawn(pythonPath, ['main.py'], {
    cwd: backendPath,
    env: { ...process.env },
    stdio: 'inherit'
  })

  backendProcess.on('error', (error) => {
    console.error('Failed to start backend:', error)
  })

  backendProcess.on('exit', (code) => {
    console.log(`Backend process exited with code ${code}`)
    backendProcess = null
  })
}

function stopBackend(): void {
  if (backendProcess) {
    console.log('Stopping backend...')
    backendProcess.kill()
    backendProcess = null
  }
}

function normalizeShellValue(value: string): string {
  let shell = value.trim()
  if (shell.startsWith('-')) {
    shell = shell.slice(1)
  }
  if (shell.includes(' ')) {
    shell = shell.split(/\s+/)[0]
  }
  return shell
}

function uniq(values: string[]): string[] {
  return Array.from(new Set(values.filter((value) => value.trim())))
}

function resolveTerminalShellCandidates(requestedShell?: string): string[] {
  const candidates: string[] = []
  if (requestedShell?.trim()) {
    candidates.push(normalizeShellValue(requestedShell))
  }

  if (process.env.SHELL?.trim()) {
    candidates.push(normalizeShellValue(process.env.SHELL))
  }

  if (process.platform === 'win32') {
    candidates.push(process.env.COMSPEC || 'powershell.exe', 'powershell.exe', 'cmd.exe')
  } else {
    candidates.push('/bin/zsh', '/bin/bash', '/bin/sh', '/usr/bin/zsh', '/usr/bin/bash', 'zsh', 'bash', 'sh')
  }

  return uniq(candidates)
}

function defaultShellArgs(shell: string): string[] {
  if (process.platform === 'win32') {
    return []
  }

  const base = path.basename(shell).toLowerCase()
  if (base === 'zsh' || base === 'bash' || base === 'fish') {
    // Login shell mirrors normal terminal launch so PATH/env sourcing is predictable.
    return ['-l']
  }

  return []
}

function isAbsoluteExecutable(filePath: string): boolean {
  if (!path.isAbsolute(filePath)) {
    return false
  }
  if (!existsSync(filePath)) {
    return false
  }
  try {
    accessSync(filePath, fsConstants.X_OK)
    return true
  } catch (_error) {
    return false
  }
}

function normalizeShellCandidates(candidates: string[]): string[] {
  const absolute = candidates.filter((candidate) => path.isAbsolute(candidate))
  const relative = candidates.filter((candidate) => !path.isAbsolute(candidate))

  const preferredAbsolute = absolute.filter((candidate) => isAbsoluteExecutable(candidate))
  return uniq([...preferredAbsolute, ...relative])
}

function getSpawnHelperCandidates(): string[] {
  let unixTerminalPath = ''
  try {
    unixTerminalPath = require.resolve('node-pty/lib/unixTerminal.js')
  } catch (_error) {
    return []
  }

  const baseDir = path.resolve(
    path.dirname(unixTerminalPath),
    `../prebuilds/${process.platform}-${process.arch}`
  )

  return uniq([
    path.join(baseDir, 'spawn-helper'),
    path.join(baseDir, 'spawn-helper').replace('app.asar', 'app.asar.unpacked'),
    path.join(baseDir, 'spawn-helper').replace(
      'node_modules.asar',
      'node_modules.asar.unpacked'
    ),
  ])
}

function resolveTerminalCwd(requestedCwd?: string): string {
  if (requestedCwd && existsSync(requestedCwd)) {
    try {
      if (statSync(requestedCwd).isDirectory()) {
        return requestedCwd
      }
    } catch (_error) {
      // Fall through to home dir fallback.
    }
  }
  return app.getPath('home')
}

function sanitizeTerminalDimension(
  value: unknown,
  fallback: number,
  min: number,
  max: number
): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return fallback
  }
  const normalized = Math.floor(value)
  if (normalized < min) {
    return min
  }
  if (normalized > max) {
    return max
  }
  return normalized
}

function normalizeExitValue(value: unknown): number | null {
  if (typeof value === 'number' && Number.isFinite(value)) {
    return value
  }
  return null
}

async function loadPtyModule(): Promise<PtyModule> {
  if (ptyModuleCache) {
    return ptyModuleCache
  }

  ensureNodePtySpawnHelperExecutable()

  try {
    const moduleRef = await import('node-pty')
    ptyModuleCache = moduleRef
    return moduleRef
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error)
    throw new Error(
      `Failed to load node-pty (${detail}). Reinstall frontend dependencies and rebuild native modules.`
    )
  }
}

function ensureNodePtySpawnHelperExecutable(): void {
  const helperCandidates = getSpawnHelperCandidates()

  for (const helperPath of helperCandidates) {
    if (!existsSync(helperPath)) {
      continue
    }
    try {
      accessSync(helperPath, fsConstants.X_OK)
      return
    } catch (_error) {
      try {
        chmodSync(helperPath, 0o755)
      } catch (chmodError) {
        const detail =
          chmodError instanceof Error ? chmodError.message : String(chmodError)
        console.warn(`Unable to chmod spawn-helper (${helperPath}): ${detail}`)
      }
    }
  }
}

function getSpawnHelperDiagnostics(): string {
  const helperCandidates = getSpawnHelperCandidates()
  if (helperCandidates.length === 0) {
    return 'spawn-helper candidates unavailable'
  }

  const details: string[] = []
  for (const helperPath of helperCandidates) {
    if (!existsSync(helperPath)) {
      details.push(`${helperPath}:missing`)
      continue
    }
    try {
      const stat = statSync(helperPath)
      const mode = (stat.mode & 0o777).toString(8)
      let executable = false
      try {
        accessSync(helperPath, fsConstants.X_OK)
        executable = true
      } catch (_error) {
        executable = false
      }
      details.push(`${helperPath}:mode=${mode},x=${executable ? '1' : '0'}`)
    } catch (error) {
      const detail = error instanceof Error ? error.message : String(error)
      details.push(`${helperPath}:stat-error=${detail}`)
    }
  }
  return details.join(' | ')
}

async function createPtyProcess(
  cwd: string,
  shell: string,
  shellArgs: string[],
  cols = DEFAULT_TERMINAL_COLS,
  rows = DEFAULT_TERMINAL_ROWS
): Promise<import('node-pty').IPty> {
  const pty = await loadPtyModule()
  return pty.spawn(shell, shellArgs, {
    name: 'xterm-256color',
    cols,
    rows,
    cwd,
    env: {
      ...process.env,
      TERM: process.env.TERM || 'xterm-256color',
      COLORTERM: process.env.COLORTERM || 'truecolor',
    },
  })
}

async function createPtyProcessWithFallback(
  requestedCwd: string,
  requestedShell?: string,
  cols = DEFAULT_TERMINAL_COLS,
  rows = DEFAULT_TERMINAL_ROWS
): Promise<{ process: import('node-pty').IPty; shell: string; cwd: string }> {
  const cwdCandidates = uniq([
    resolveTerminalCwd(requestedCwd),
    app.getPath('home'),
    '/',
  ])
  const shellCandidates = normalizeShellCandidates(resolveTerminalShellCandidates(requestedShell))
  const shellAttempts = shellCandidates.map((shell) => {
    const args = defaultShellArgs(shell)
    return {
      shell,
      args,
      label: args.length ? `${shell} ${args.join(' ')}` : shell,
    }
  })
  const errors: string[] = []

  for (const shellAttempt of shellAttempts) {
    for (const cwd of cwdCandidates) {
      try {
        const process = await createPtyProcess(
          cwd,
          shellAttempt.shell,
          shellAttempt.args,
          cols,
          rows
        )
        return { process, shell: shellAttempt.shell, cwd }
      } catch (error) {
        const detail = error instanceof Error ? error.message : String(error)
        errors.push(`${shellAttempt.label} @ ${cwd}: ${detail}`)
      }
    }
  }

  const diagnostic = errors.slice(0, 8).join(' | ')
  const helperDiagnostic = getSpawnHelperDiagnostics()
  throw new Error(
    `Unable to spawn terminal process. Tried ${shellAttempts.length} shells. ${diagnostic}. Helper: ${helperDiagnostic}`
  )
}

function emitTerminalEvent(
  channel: 'terminal:data' | 'terminal:exit' | 'terminal:error',
  payload: Record<string, unknown>
): void {
  if (!mainWindow || mainWindow.isDestroyed()) {
    return
  }
  mainWindow.webContents.send(channel, payload)
}

function truncateTerminalBuffer(buffer: string): string {
  if (buffer.length <= TERMINAL_BUFFER_LIMIT) {
    return buffer
  }
  return buffer.slice(buffer.length - TERMINAL_BUFFER_LIMIT)
}

function getTerminalSessionSnapshot(session: TerminalSession) {
  return {
    sessionId: session.id,
    cwd: session.cwd,
    shell: session.shell,
    buffer: session.buffer,
    hasExited: session.hasExited,
    exitCode: session.exitCode,
  }
}

async function createTerminalSession(
  requestedCwd?: string,
  requestedShell?: string,
  cols = DEFAULT_TERMINAL_COLS,
  rows = DEFAULT_TERMINAL_ROWS
) {
  const targetCwd = resolveTerminalCwd(requestedCwd)
  const normalizedCols = sanitizeTerminalDimension(
    cols,
    DEFAULT_TERMINAL_COLS,
    MIN_TERMINAL_COLS,
    MAX_TERMINAL_COLS
  )
  const normalizedRows = sanitizeTerminalDimension(
    rows,
    DEFAULT_TERMINAL_ROWS,
    MIN_TERMINAL_ROWS,
    MAX_TERMINAL_ROWS
  )
  let processHandle: import('node-pty').IPty
  let shell = ''
  let cwd = ''

  try {
    const result = await createPtyProcessWithFallback(
      targetCwd,
      requestedShell,
      normalizedCols,
      normalizedRows
    )
    processHandle = result.process
    shell = result.shell
    cwd = result.cwd
  } catch (firstError) {
    const firstDetail =
      firstError instanceof Error ? firstError.message : String(firstError)
    if (firstDetail.includes('posix_spawnp failed')) {
      ensureNodePtySpawnHelperExecutable()
      const retry = await createPtyProcessWithFallback(
        targetCwd,
        requestedShell,
        normalizedCols,
        normalizedRows
      )
      processHandle = retry.process
      shell = retry.shell
      cwd = retry.cwd
    } else {
      throw firstError
    }
  }

  const sessionId = randomUUID()

  const session: TerminalSession = {
    id: sessionId,
    process: processHandle,
    cwd,
    shell,
    buffer: '',
    hasExited: false,
    exitCode: null,
  }
  terminalSessions.set(sessionId, session)

  processHandle.onData((text: string) => {
    session.buffer = truncateTerminalBuffer(session.buffer + text)
    emitTerminalEvent('terminal:data', { sessionId, data: text })
  })

  processHandle.onExit((event: { exitCode: number; signal?: number }) => {
    session.hasExited = true
    const exitCode = normalizeExitValue(event.exitCode)
    const signal = normalizeExitValue(event.signal)
    session.exitCode = exitCode
    emitTerminalEvent('terminal:exit', {
      sessionId,
      code: exitCode,
      signal,
    })
  })

  return getTerminalSessionSnapshot(session)
}

function killTerminalSession(sessionId: string): boolean {
  const session = terminalSessions.get(sessionId)
  if (!session) {
    return false
  }
  if (!session.hasExited) {
    try {
      session.process.kill()
    } catch (error) {
      emitTerminalEvent('terminal:error', {
        sessionId,
        error: error instanceof Error ? error.message : String(error),
      })
      return false
    }
  }
  return true
}

function stopAllTerminalSessions(): void {
  for (const session of terminalSessions.values()) {
    if (!session.hasExited) {
      session.process.kill()
    }
  }
  terminalSessions.clear()
}

// Wait for backend to be ready
async function waitForBackend(maxAttempts = 30): Promise<boolean> {
  for (let i = 0; i < maxAttempts; i++) {
    try {
      const response = await fetch('http://127.0.0.1:8000/health')
      if (response.ok) {
        console.log('Backend is ready!')
        return true
      }
    } catch (error) {
      // Backend not ready yet
    }
    await new Promise(resolve => setTimeout(resolve, 500))
  }
  console.error('Backend failed to start')
  return false
}

// App lifecycle
app.whenReady().then(async () => {
  // Start backend server
  startBackend()

  // Wait for backend to be ready
  const backendReady = await waitForBackend()

  if (!backendReady) {
    console.error('Could not connect to backend. Creating window anyway...')
  }

  createWindow()

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow()
    }
  })
})

app.on('window-all-closed', () => {
  stopAllTerminalSessions()
  stopBackend()
  if (process.platform !== 'darwin') {
    app.quit()
  }
})

app.on('before-quit', () => {
  stopAllTerminalSessions()
  stopBackend()
})

// IPC Handlers
ipcMain.handle('select-directory', async () => {
  const result = await dialog.showOpenDialog({
    properties: ['openDirectory']
  })

  if (result.canceled) {
    return null
  }

  return result.filePaths[0]
})

ipcMain.handle('get-backend-url', () => {
  return 'http://127.0.0.1:8000'
})

ipcMain.handle(
  'terminal-create-session',
  async (
    _event,
    payload?: { cwd?: unknown; shell?: unknown; cols?: unknown; rows?: unknown }
  ) => {
    try {
      const cwd = typeof payload?.cwd === 'string' ? payload.cwd : undefined
      const shell = typeof payload?.shell === 'string' ? payload.shell : undefined
      const cols = sanitizeTerminalDimension(
        payload?.cols,
        DEFAULT_TERMINAL_COLS,
        MIN_TERMINAL_COLS,
        MAX_TERMINAL_COLS
      )
      const rows = sanitizeTerminalDimension(
        payload?.rows,
        DEFAULT_TERMINAL_ROWS,
        MIN_TERMINAL_ROWS,
        MAX_TERMINAL_ROWS
      )
      return await createTerminalSession(
        cwd,
        shell,
        cols,
        rows
      )
    } catch (error) {
      const detail = error instanceof Error ? error.message : String(error)
      throw new Error(`Failed to create terminal session: ${detail}`)
    }
  }
)

ipcMain.handle(
  'terminal-write',
  (_event, payload: { sessionId: unknown; data: unknown }) => {
    if (
      !payload ||
      typeof payload.sessionId !== 'string' ||
      typeof payload.data !== 'string'
    ) {
      return { ok: false, error: 'Invalid terminal write payload' }
    }

    const session = terminalSessions.get(payload.sessionId)
    if (!session || session.hasExited) {
      return { ok: false, error: 'Terminal session is not active' }
    }

    if (!payload.data.length) {
      return { ok: true }
    }

    try {
      session.process.write(payload.data)
    } catch (error) {
      return {
        ok: false,
        error: error instanceof Error ? error.message : String(error),
      }
    }
    return { ok: true }
  }
)

ipcMain.handle(
  'terminal-resize-session',
  (_event, payload: { sessionId: unknown; cols: unknown; rows: unknown }) => {
    if (!payload || typeof payload.sessionId !== 'string') {
      return { ok: false, error: 'Invalid terminal resize payload' }
    }
    const session = terminalSessions.get(payload.sessionId)
    if (!session || session.hasExited) {
      return { ok: false, error: 'Terminal session is not active' }
    }
    const cols = sanitizeTerminalDimension(
      payload.cols,
      DEFAULT_TERMINAL_COLS,
      MIN_TERMINAL_COLS,
      MAX_TERMINAL_COLS
    )
    const rows = sanitizeTerminalDimension(
      payload.rows,
      DEFAULT_TERMINAL_ROWS,
      MIN_TERMINAL_ROWS,
      MAX_TERMINAL_ROWS
    )
    try {
      session.process.resize(cols, rows)
    } catch (error) {
      return {
        ok: false,
        error: error instanceof Error ? error.message : String(error),
      }
    }
    return { ok: true }
  }
)

ipcMain.handle('terminal-kill-session', (_event, sessionId: string) => {
  return { ok: killTerminalSession(sessionId) }
})

ipcMain.handle('terminal-get-session', (_event, sessionId: string) => {
  const session = terminalSessions.get(sessionId)
  if (!session) {
    return null
  }
  return getTerminalSessionSnapshot(session)
})
