import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { Terminal } from '@xterm/xterm'
import type { FitAddon } from '@xterm/addon-fit'
import '@xterm/xterm/css/xterm.css'
import { useProjectStore } from '../stores/projectStore'

const FALLBACK_COLS = 120
const FALLBACK_ROWS = 30
const MIN_COLS = 40
const MIN_ROWS = 10
const CHAR_WIDTH_PX = 8
const CHAR_HEIGHT_PX = 18

type Disposable = { dispose: () => void }

function estimateTerminalSize(container: HTMLDivElement | null): {
  cols: number
  rows: number
} {
  if (!container) {
    return { cols: FALLBACK_COLS, rows: FALLBACK_ROWS }
  }
  return {
    cols: Math.max(MIN_COLS, Math.floor(container.clientWidth / CHAR_WIDTH_PX)),
    rows: Math.max(MIN_ROWS, Math.floor(container.clientHeight / CHAR_HEIGHT_PX)),
  }
}

export default function TerminalPanel() {
  const currentProject = useProjectStore((state) => state.currentProject)
  const runtimeProviders = useProjectStore((state) => state.runtimeProviders)
  const defaultRuntimeProvider = useProjectStore(
    (state) => state.defaultRuntimeProvider
  )
  const runtimeSelectionRequired = useProjectStore(
    (state) => state.runtimeSelectionRequired
  )

  const hostRef = useRef<HTMLDivElement>(null)
  const terminalRef = useRef<Terminal | null>(null)
  const fitAddonRef = useRef<FitAddon | null>(null)
  const keyboardDisposableRef = useRef<Disposable | null>(null)
  const sessionIdRef = useRef<string | null>(null)
  const resizeObserverRef = useRef<ResizeObserver | null>(null)

  const [sessionId, setSessionId] = useState<string | null>(null)
  const [input, setInput] = useState('')
  const [isStarting, setIsStarting] = useState(false)
  const [isRunning, setIsRunning] = useState(false)
  const [terminalReady, setTerminalReady] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const codexAvailable = useMemo(
    () => runtimeProviders.some((provider) => provider.id === 'codex' && provider.available),
    [runtimeProviders]
  )
  const claudeAvailable = useMemo(
    () => runtimeProviders.some((provider) => provider.id === 'claude' && provider.available),
    [runtimeProviders]
  )

  const getCurrentSize = useCallback((): { cols: number; rows: number } => {
    const proposed = fitAddonRef.current?.proposeDimensions?.()
    if (proposed && proposed.cols > 0 && proposed.rows > 0) {
      return {
        cols: Math.max(MIN_COLS, proposed.cols),
        rows: Math.max(MIN_ROWS, proposed.rows),
      }
    }
    return estimateTerminalSize(hostRef.current)
  }, [])

  useEffect(() => {
    sessionIdRef.current = sessionId
  }, [sessionId])

  useEffect(() => {
    if (!window.electron || !hostRef.current) {
      setTerminalReady(false)
      return
    }

    let mounted = true

    const initializeTerminal = async () => {
      try {
        const [{ Terminal: Xterm }, { FitAddon: XtermFitAddon }] = await Promise.all([
          import('@xterm/xterm'),
          import('@xterm/addon-fit'),
        ])
        if (!mounted || !hostRef.current) {
          return
        }

        const term = new Xterm({
          cursorBlink: true,
          fontFamily:
            '"JetBrains Mono", "SF Mono", "Menlo", "Monaco", monospace',
          fontSize: 12,
          lineHeight: 1.25,
          scrollback: 10000,
          theme: {
            background: '#0a0a0c',
            foreground: '#e4dfd8',
            cursor: '#c48a3f',
            selectionBackground: 'rgba(196, 138, 63, 0.35)',
          },
        })
        const fitAddon = new XtermFitAddon()
        term.loadAddon(fitAddon)
        term.open(hostRef.current)
        fitAddon.fit()

        terminalRef.current = term
        fitAddonRef.current = fitAddon
        setTerminalReady(true)
        term.writeln('[terminal ready]')

        keyboardDisposableRef.current = term.onData((data) => {
          const activeSessionId = sessionIdRef.current
          if (!activeSessionId || !window.electron?.writeTerminal) {
            return
          }
          void window.electron.writeTerminal(activeSessionId, data)
        })
      } catch (initError) {
        const detail = initError instanceof Error ? initError.message : String(initError)
        setError(`Terminal renderer failed to initialize: ${detail}`)
      }
    }

    void initializeTerminal()

    return () => {
      mounted = false
      keyboardDisposableRef.current?.dispose()
      keyboardDisposableRef.current = null
      resizeObserverRef.current?.disconnect()
      resizeObserverRef.current = null
      terminalRef.current?.dispose()
      terminalRef.current = null
      fitAddonRef.current = null
      setTerminalReady(false)
    }
  }, [])

  useEffect(() => {
    if (!window.electron?.onTerminalData) {
      return
    }

    const offData = window.electron.onTerminalData((event) => {
      if (!sessionIdRef.current || event.sessionId !== sessionIdRef.current) {
        return
      }
      terminalRef.current?.write(event.data)
      setIsRunning(true)
    })

    const offExit = window.electron.onTerminalExit((event) => {
      if (!sessionIdRef.current || event.sessionId !== sessionIdRef.current) {
        return
      }
      const exitCodeText =
        typeof event.code === 'number' ? `, code ${event.code}` : ''
      const signalText =
        typeof event.signal === 'number' ? `, signal ${event.signal}` : ''
      terminalRef.current?.writeln(
        `\r\n[session exited${exitCodeText}${signalText}]`
      )
      setIsRunning(false)
    })

    const offError = window.electron.onTerminalError((event) => {
      if (!sessionIdRef.current || event.sessionId !== sessionIdRef.current) {
        return
      }
      setError(event.error || 'Terminal error')
      setIsRunning(false)
    })

    return () => {
      offData()
      offExit()
      offError()
    }
  }, [])

  useEffect(() => {
    const activeSessionId = sessionIdRef.current
    if (!activeSessionId || !window.electron?.resizeTerminalSession) {
      return
    }

    const applyResize = () => {
      fitAddonRef.current?.fit()
      const size = getCurrentSize()
      void window.electron.resizeTerminalSession(activeSessionId, size.cols, size.rows)
    }

    applyResize()
    window.addEventListener('resize', applyResize)

    if (hostRef.current && typeof ResizeObserver !== 'undefined') {
      const observer = new ResizeObserver(() => applyResize())
      observer.observe(hostRef.current)
      resizeObserverRef.current = observer
    }

    return () => {
      window.removeEventListener('resize', applyResize)
      resizeObserverRef.current?.disconnect()
      resizeObserverRef.current = null
    }
  }, [getCurrentSize, sessionId])

  const ensureSession = async (): Promise<string | null> => {
    if (!window.electron?.createTerminalSession || !window.electron?.writeTerminal) {
      setError('Terminal integration is only available in Electron runtime.')
      return null
    }

    if (sessionIdRef.current && isRunning) {
      return sessionIdRef.current
    }

    try {
      setIsStarting(true)
      setError(null)
      const size = getCurrentSize()
      const session = await window.electron.createTerminalSession({
        cwd: currentProject?.path,
        cols: size.cols,
        rows: size.rows,
      })
      setSessionId(session.sessionId)
      sessionIdRef.current = session.sessionId
      setIsRunning(!session.hasExited)

      terminalRef.current?.writeln(
        `\r\n[session ${session.sessionId.slice(0, 8)} started in ${session.cwd}]`
      )
      if (session.buffer) {
        terminalRef.current?.write(session.buffer)
      }
      return session.sessionId
    } catch (sessionError) {
      setError(
        sessionError instanceof Error ? sessionError.message : String(sessionError)
      )
      return null
    } finally {
      setIsStarting(false)
    }
  }

  const writeToTerminal = async (data: string): Promise<boolean> => {
    if (!window.electron?.writeTerminal) {
      setError('Terminal bridge is unavailable.')
      return false
    }
    const activeSessionId = await ensureSession()
    if (!activeSessionId) {
      return false
    }
    const result = await window.electron.writeTerminal(activeSessionId, data)
    if (!result.ok) {
      setError(result.error || 'Failed to write to terminal session.')
      setIsRunning(false)
      return false
    }
    return true
  }

  const startShell = async () => {
    await ensureSession()
  }

  const stopSession = async () => {
    if (!sessionIdRef.current || !window.electron?.killTerminalSession) {
      return
    }
    await window.electron.killTerminalSession(sessionIdRef.current)
    setIsRunning(false)
  }

  const runProviderCommand = async (providerId: 'codex' | 'claude') => {
    const command = providerId === 'codex' ? 'codex\n' : 'claude\n'
    await writeToTerminal(command)
  }

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const text = input.trim()
    if (!text) {
      return
    }
    const success = await writeToTerminal(`${text}\n`)
    if (success) {
      setInput('')
    }
  }

  const statusLabel = isStarting
    ? 'starting'
    : isRunning
    ? 'running'
    : sessionId
    ? 'stopped'
    : 'idle'

  return (
    <div className="h-full flex flex-col bg-surface">
      <div className="px-4 py-2 border-b border-border flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <div className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em]">
            Terminal Session
          </div>
          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-obsidian/70 border border-border/60 text-cream-faint">
            {statusLabel}
          </span>
          {defaultRuntimeProvider && (
            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-copper/10 border border-copper/20 text-copper">
              default: {defaultRuntimeProvider}
            </span>
          )}
          {!terminalReady && (
            <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-obsidian/70 border border-border/60 text-cream-faint">
              loading renderer
            </span>
          )}
        </div>
        <div className="text-[10px] text-cream-faint truncate max-w-[42%]">
          {currentProject?.path || 'No project selected'}
        </div>
      </div>

      {runtimeSelectionRequired && (
        <div className="mx-4 mt-3 text-[11px] bg-copper/8 border border-copper/20 rounded-md p-2 text-copper">
          Select a runtime provider first, then launch a terminal session.
        </div>
      )}

      {error && (
        <button
          className="mx-4 mt-3 text-left text-[11px] bg-danger/10 border border-danger/20 rounded-md p-2 text-danger hover:bg-danger/15"
          onClick={() => setError(null)}
        >
          {error}
        </button>
      )}

      <div className="px-4 pt-3 flex flex-wrap gap-2">
        <button
          onClick={startShell}
          disabled={isStarting || !terminalReady}
          className="px-2.5 py-1 text-[11px] rounded border bg-obsidian/60 border-border/60 text-cream-dim hover:text-cream disabled:opacity-50"
        >
          {sessionId ? 'Reconnect Shell' : 'Start Shell'}
        </button>
        <button
          onClick={() => void runProviderCommand('codex')}
          disabled={!codexAvailable || isStarting || !terminalReady}
          className="px-2.5 py-1 text-[11px] rounded border bg-copper/10 border-copper/25 text-copper hover:bg-copper/15 disabled:opacity-40"
        >
          Run Codex
        </button>
        <button
          onClick={() => void runProviderCommand('claude')}
          disabled={!claudeAvailable || isStarting || !terminalReady}
          className="px-2.5 py-1 text-[11px] rounded border bg-lavender/10 border-lavender/25 text-lavender-bright hover:bg-lavender/15 disabled:opacity-40"
        >
          Run Claude
        </button>
        <button
          onClick={() => void writeToTerminal('\u0003')}
          disabled={!sessionId}
          className="px-2.5 py-1 text-[11px] rounded border bg-danger/10 border-danger/25 text-danger hover:bg-danger/15 disabled:opacity-40"
        >
          Ctrl+C
        </button>
        <button
          onClick={stopSession}
          disabled={!sessionId}
          className="px-2.5 py-1 text-[11px] rounded border bg-obsidian/60 border-border/60 text-cream-faint hover:text-cream disabled:opacity-40"
        >
          Stop
        </button>
        <button
          onClick={() => terminalRef.current?.clear()}
          disabled={!terminalReady}
          className="px-2.5 py-1 text-[11px] rounded border bg-obsidian/60 border-border/60 text-cream-faint hover:text-cream disabled:opacity-40"
        >
          Clear
        </button>
      </div>

      <div
        ref={hostRef}
        className="mx-4 my-3 flex-1 overflow-hidden rounded-md border border-border/60 bg-obsidian"
      />

      <form onSubmit={onSubmit} className="px-4 pb-3">
        <div className="flex items-center gap-2">
          <input
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="Type command and press Enter..."
            className="flex-1 rounded-md bg-obsidian border border-border/60 px-3 py-2 text-[12px] text-cream placeholder:text-cream-faint focus:outline-none focus:border-copper/40"
            disabled={isStarting || !terminalReady}
          />
          <button
            type="submit"
            disabled={!input.trim() || isStarting || !terminalReady}
            className="px-3 py-2 rounded text-[11px] font-medium border border-copper/30 bg-copper/15 text-copper hover:bg-copper/25 disabled:opacity-40 disabled:cursor-not-allowed"
          >
            Send
          </button>
        </div>
      </form>
    </div>
  )
}
