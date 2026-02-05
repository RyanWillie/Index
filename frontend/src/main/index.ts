import { app, BrowserWindow, ipcMain, dialog } from 'electron'
import { join } from 'path'
import { spawn, ChildProcess } from 'child_process'
import path from 'path'

let mainWindow: BrowserWindow | null = null
let backendProcess: ChildProcess | null = null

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

  // Open DevTools in development
  if (process.env.NODE_ENV === 'development') {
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
  stopBackend()
  if (process.platform !== 'darwin') {
    app.quit()
  }
})

app.on('before-quit', () => {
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
