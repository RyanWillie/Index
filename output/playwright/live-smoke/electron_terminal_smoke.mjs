import fs from 'node:fs/promises'
import path from 'node:path'
import { _electron as electron } from 'playwright'

const repoRoot = '/Users/ryanwilliamson/Development/Projects/Index'
const frontendDir = path.join(repoRoot, 'frontend')
const mainEntry = path.join(frontendDir, 'dist-electron/main/index.js')
const outDir = path.join(repoRoot, 'output/playwright/live-smoke')

const results = {
  startedAt: new Date().toISOString(),
  steps: [],
  console: [],
  pageErrors: [],
  artifacts: {},
  terminal: {
    sessionId: null,
    shell: null,
    cwd: null,
    hasExited: null,
    exitCode: null,
    bufferLength: 0,
    bufferTailContainsCodex: false,
    bufferTailContainsClaude: false,
  },
}

function step(name, status, detail = '') {
  results.steps.push({
    at: new Date().toISOString(),
    name,
    status,
    detail,
  })
}

async function poll(fn, { timeoutMs = 30000, intervalMs = 500 } = {}) {
  const start = Date.now()
  while (Date.now() - start < timeoutMs) {
    const value = await fn()
    if (value) return value
    await new Promise((resolve) => setTimeout(resolve, intervalMs))
  }
  return null
}

await fs.mkdir(outDir, { recursive: true })

let electronApp
try {
  step('launch', 'start', 'Launching Electron via Playwright')
  electronApp = await electron.launch({
    cwd: frontendDir,
    args: [mainEntry],
    timeout: 120000,
    env: {
      ...process.env,
      NODE_ENV: 'development',
    },
  })
  step('launch', 'ok')

  const page = await electronApp.firstWindow({ timeout: 120000 })

  page.on('console', (msg) => {
    results.console.push({
      type: msg.type(),
      text: msg.text(),
    })
  })

  page.on('pageerror', (err) => {
    results.pageErrors.push(String(err))
  })

  await page.waitForLoadState('domcontentloaded')

  const initialShot = path.join(outDir, 'electron_initial.png')
  await page.screenshot({ path: initialShot, fullPage: true })
  results.artifacts.initialScreenshot = initialShot

  step('runtime-selector', 'start', 'Handling provider modal if present')
  const selectorVisible = await page
    .getByText('Runtime Setup')
    .isVisible()
    .catch(() => false)

  if (selectorVisible) {
    const codexRadio = page.locator('input[name="runtime-provider"][value="codex"]')
    const claudeRadio = page.locator('input[name="runtime-provider"][value="claude"]')

    if ((await codexRadio.count()) > 0 && (await codexRadio.isEnabled())) {
      await codexRadio.check()
    } else if ((await claudeRadio.count()) > 0 && (await claudeRadio.isEnabled())) {
      await claudeRadio.check()
    } else {
      const fallbackRadio = page.locator('input[name="runtime-provider"]:enabled').first()
      if ((await fallbackRadio.count()) > 0) {
        await fallbackRadio.check()
      }
    }

    const useProvider = page.getByRole('button', { name: 'Use Provider' })
    if (await useProvider.isEnabled()) {
      await useProvider.click()
      await page.getByText('Runtime Setup').waitFor({ state: 'hidden', timeout: 20000 })
    }
  }
  step('runtime-selector', 'ok')

  step('terminal-tab', 'start', 'Opening terminal tab and initializing hook')
  await page.getByRole('button', { name: 'Terminal' }).click()
  await page.getByText('Terminal Session').waitFor({ timeout: 20000 })

  await page.evaluate(() => {
    const win = window
    if (!win.electron || typeof win.electron.createTerminalSession !== 'function') {
      throw new Error('window.electron.createTerminalSession is unavailable')
    }

    if (!win.__terminalSessionHooked) {
      const original = win.electron.createTerminalSession.bind(win.electron)
      win.__terminalSessionHooked = true
      win.__terminalSessions = []
      win.electron.createTerminalSession = async (...args) => {
        const snapshot = await original(...args)
        win.__terminalSessions.push(snapshot)
        win.__lastTerminalSession = snapshot
        return snapshot
      }
    }
  })
  step('terminal-tab', 'ok')

  step('start-shell', 'start')
  const startButton = page
    .getByRole('button', { name: 'Start Shell' })
    .or(page.getByRole('button', { name: 'Reconnect Shell' }))
  await startButton.click()

  const sessionId = await poll(
    () =>
      page.evaluate(() => {
        return window.__lastTerminalSession?.sessionId || null
      }),
    { timeoutMs: 30000, intervalMs: 500 }
  )

  if (!sessionId) {
    throw new Error('Terminal session was not created after clicking Start Shell')
  }
  results.terminal.sessionId = sessionId
  step('start-shell', 'ok', `Session ${sessionId}`)

  const codexButton = page.getByRole('button', { name: 'Run Codex' })
  const claudeButton = page.getByRole('button', { name: 'Run Claude' })

  step('run-codex', 'start')
  const codexEnabled = await codexButton.isEnabled()
  if (codexEnabled) {
    await codexButton.click()
    await page.waitForTimeout(3000)
    step('run-codex', 'ok', 'Clicked Run Codex')
  } else {
    step('run-codex', 'skipped', 'Run Codex button disabled')
  }

  step('run-claude', 'start')
  const claudeEnabled = await claudeButton.isEnabled()
  if (claudeEnabled) {
    await claudeButton.click()
    await page.waitForTimeout(3000)
    step('run-claude', 'ok', 'Clicked Run Claude')
  } else {
    step('run-claude', 'skipped', 'Run Claude button disabled')
  }

  const finalShot = path.join(outDir, 'electron_terminal_after_commands.png')
  await page.screenshot({ path: finalShot, fullPage: true })
  results.artifacts.finalScreenshot = finalShot

  const terminalSnapshot = await page.evaluate(async () => {
    const sessionId = window.__lastTerminalSession?.sessionId
    if (!sessionId || !window.electron?.getTerminalSession) {
      return null
    }
    return window.electron.getTerminalSession(sessionId)
  })

  if (terminalSnapshot) {
    const buffer = terminalSnapshot.buffer || ''
    results.terminal.shell = terminalSnapshot.shell
    results.terminal.cwd = terminalSnapshot.cwd
    results.terminal.hasExited = terminalSnapshot.hasExited
    results.terminal.exitCode = terminalSnapshot.exitCode
    results.terminal.bufferLength = buffer.length
    results.terminal.bufferTailContainsCodex = /codex/i.test(buffer)
    results.terminal.bufferTailContainsClaude = /claude/i.test(buffer)

    const tail = buffer.slice(-12000)
    const tailPath = path.join(outDir, 'terminal_buffer_tail.txt')
    await fs.writeFile(tailPath, tail, 'utf8')
    results.artifacts.terminalBufferTail = tailPath
  }

  const uiText = await page.locator('body').innerText()
  const textPath = path.join(outDir, 'ui_text_snapshot.txt')
  await fs.writeFile(textPath, uiText, 'utf8')
  results.artifacts.uiTextSnapshot = textPath
} catch (error) {
  step('smoke', 'error', error instanceof Error ? error.message : String(error))
  results.error = error instanceof Error ? error.message : String(error)
} finally {
  if (electronApp) {
    try {
      await electronApp.close()
    } catch (_error) {
      // Ignore close failures for cleanup path.
    }
  }

  results.finishedAt = new Date().toISOString()
  const resultPath = path.join(outDir, 'electron_terminal_smoke_results.json')
  await fs.writeFile(resultPath, JSON.stringify(results, null, 2), 'utf8')
  console.log(`RESULT_PATH=${resultPath}`)
  console.log(JSON.stringify(results, null, 2))

  if (results.error) {
    process.exitCode = 1
  }
}
