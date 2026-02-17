import fs from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { _electron as electron } from 'playwright'

const frontendDir = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(frontendDir, '..')
const mainEntry = path.join(frontendDir, 'dist-electron/main/index.js')
const outDir = path.join(repoRoot, 'output/playwright/live-smoke')
const summaryPath = path.join(outDir, 'electron_mcp_settings_smoke_results.json')

const results = {
  startedAt: new Date().toISOString(),
  steps: [],
  artifacts: {},
  statusSummary: {
    overall: null,
    endpoint: null,
    probe: null,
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

async function resolveAppWindow(electronApp) {
  return poll(async () => {
    const windows = electronApp.windows()
    for (const candidate of windows) {
      let url = ''
      try {
        url = candidate.url()
      } catch (_error) {
        continue
      }

      if (url.startsWith('devtools://') || url.startsWith('chrome-devtools://')) {
        continue
      }

      try {
        const hasRoot = await candidate.locator('#root').count()
        if (hasRoot > 0) {
          return candidate
        }
      } catch (_error) {
        // Window may have closed between checks.
      }
    }
    return null
  }, { timeoutMs: 120000, intervalMs: 500 })
}

await fs.mkdir(outDir, { recursive: true })
await fs.access(mainEntry).catch(() => {
  throw new Error(
    `Missing Electron main bundle at ${mainEntry}. Run: npm --prefix frontend run smoke:terminal:fresh`
  )
})

let electronApp
let page
try {
  step('launch', 'start', 'Launching Electron')
  electronApp = await electron.launch({
    cwd: frontendDir,
    args: [mainEntry],
    timeout: 120000,
    env: {
      ...process.env,
      NODE_ENV: 'development',
      ELECTRON_DISABLE_DEVTOOLS: '1',
    },
  })
  step('launch', 'ok')

  page = await resolveAppWindow(electronApp)
  if (!page) {
    throw new Error('Unable to locate Electron app window')
  }

  await page.waitForLoadState('domcontentloaded')

  const initialShot = path.join(outDir, 'electron_mcp_settings_initial.png')
  await page.screenshot({ path: initialShot, fullPage: true })
  results.artifacts.initialScreenshot = initialShot

  step('runtime-selector', 'start')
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
      const firstEnabled = page.locator('input[name="runtime-provider"]:enabled').first()
      if ((await firstEnabled.count()) > 0) {
        await firstEnabled.check()
      }
    }

    const useProvider = page.getByRole('button', { name: 'Use Provider' })
    if (await useProvider.isEnabled()) {
      await useProvider.click()
      await page.getByText('Runtime Setup').waitFor({ state: 'hidden', timeout: 20000 })
    }
  }
  step('runtime-selector', 'ok')

  step('open-settings', 'start')
  await page.getByRole('button', { name: 'Open Settings' }).click()
  await page.getByText('MCP Server Status').waitFor({ timeout: 20000 })
  step('open-settings', 'ok')

  const refresh = page.getByRole('button', { name: /Refresh Status|Refreshing/ })
  if (await refresh.isEnabled()) {
    step('refresh-status', 'start')
    await refresh.click()
    await page.waitForTimeout(1000)
    step('refresh-status', 'ok')
  }

  const probe = page.getByRole('button', { name: /Probe \/mcp|Probing/ })
  if (await probe.isEnabled()) {
    step('probe-endpoint', 'start')
    await probe.click()
    await page.waitForTimeout(1500)
    step('probe-endpoint', 'ok')
  }

  const panelShot = path.join(outDir, 'electron_mcp_settings_panel.png')
  await page.screenshot({ path: panelShot, fullPage: true })
  results.artifacts.panelScreenshot = panelShot

  const panelText = await page.locator('[data-testid="mcp-settings-panel"]').innerText()
  const panelTextPath = path.join(outDir, 'electron_mcp_settings_panel_text.txt')
  await fs.writeFile(panelTextPath, panelText, 'utf8')
  results.artifacts.panelText = panelTextPath

  const statusSummary = await page.evaluate(() => {
    const panel = document.querySelector('[data-testid="mcp-settings-panel"]')
    const text = panel?.textContent || ''
    const overallMatch = text.match(/Running|Startup failed|FastMCP dependency missing|Unknown/)
    const endpointMatch = text.match(/http:\/\/[^\s]+\/mcp/)
    const probeMatch = text.match(/Reachable \(\d+\)|Unreachable/)

    return {
      overall: overallMatch ? overallMatch[0] : null,
      endpoint: endpointMatch ? endpointMatch[0] : null,
      probe: probeMatch ? probeMatch[0] : null,
    }
  })
  results.statusSummary = statusSummary
} catch (error) {
  step('smoke', 'error', error instanceof Error ? error.message : String(error))
  results.error = error instanceof Error ? error.message : String(error)

  if (page) {
    try {
      const errorShot = path.join(outDir, 'electron_mcp_settings_error.png')
      await page.screenshot({ path: errorShot, fullPage: true })
      results.artifacts.errorScreenshot = errorShot
    } catch (_captureError) {
      // Best effort error artifact.
    }
  }
} finally {
  if (electronApp) {
    try {
      await electronApp.close()
    } catch (_closeError) {
      // Ignore close errors.
    }
  }

  results.completedAt = new Date().toISOString()
  await fs.writeFile(summaryPath, JSON.stringify(results, null, 2), 'utf8')
}

if (results.error) {
  process.exitCode = 1
}
