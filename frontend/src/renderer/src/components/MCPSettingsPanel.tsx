import { useCallback, useEffect, useMemo, useState } from 'react'
import type { MCPProbeResult, MCPStatus } from '../types'
import { apiClient } from '../services/api'

interface MCPSettingsPanelProps {
  open: boolean
  onClose: () => void
}

function StatusChip({ value }: { value: boolean }) {
  return (
    <span
      className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase tracking-wide ${
        value
          ? 'bg-success/15 text-success border border-success/30'
          : 'bg-danger/15 text-danger border border-danger/30'
      }`}
    >
      {value ? 'yes' : 'no'}
    </span>
  )
}

export default function MCPSettingsPanel({ open, onClose }: MCPSettingsPanelProps) {
  const [status, setStatus] = useState<MCPStatus | null>(null)
  const [statusError, setStatusError] = useState<string | null>(null)
  const [loadingStatus, setLoadingStatus] = useState(false)

  const [probeResult, setProbeResult] = useState<MCPProbeResult | null>(null)
  const [probeLoading, setProbeLoading] = useState(false)

  const loadStatus = useCallback(async () => {
    try {
      setLoadingStatus(true)
      setStatusError(null)
      const payload = await apiClient.getMcpStatus()
      setStatus(payload)
    } catch (error) {
      setStatusError(error instanceof Error ? error.message : String(error))
    } finally {
      setLoadingStatus(false)
    }
  }, [])

  useEffect(() => {
    if (!open) return
    void loadStatus()
  }, [open, loadStatus])

  const overallState = useMemo(() => {
    if (!status) return 'unknown'
    if (
      status.fastmcp_available &&
      status.asgi_app_ready &&
      status.session_manager_running
    ) {
      return 'running'
    }
    if (!status.fastmcp_available) return 'missing_dependency'
    return 'startup_error'
  }, [status])

  const handleProbe = async () => {
    setProbeLoading(true)
    try {
      const result = await apiClient.probeMcpEndpoint()
      setProbeResult(result)
    } finally {
      setProbeLoading(false)
    }
  }

  if (!open) return null

  return (
    <div className="absolute inset-0 z-50 bg-obsidian/75 backdrop-blur-sm flex items-center justify-center p-6">
      <div
        className="w-full max-w-2xl bg-surface border border-border rounded-lg shadow-2xl p-5"
        data-testid="mcp-settings-panel"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="text-[11px] uppercase tracking-[0.14em] text-copper font-semibold">
              Settings
            </div>
            <h2 className="mt-1 text-base text-cream font-medium">MCP Server Status</h2>
            <p className="mt-2 text-[12px] text-cream-dim leading-relaxed">
              Validate that the FastMCP server is initialized and reachable at runtime.
            </p>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 text-cream-dim hover:text-copper rounded transition-colors duration-200"
            aria-label="Close MCP settings"
          >
            <svg className="w-[18px] h-[18px]" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div className="mt-4 rounded-md border border-border/70 bg-surface-light px-3 py-2">
          <div className="text-[11px] text-cream-dim uppercase tracking-wide">Overall</div>
          <div className="mt-1 text-sm text-cream">
            {overallState === 'running' && 'Running'}
            {overallState === 'missing_dependency' && 'FastMCP dependency missing'}
            {overallState === 'startup_error' && 'Startup failed'}
            {overallState === 'unknown' && 'Unknown'}
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-3">
          <div className="rounded-md border border-border/70 bg-surface-light px-3 py-2">
            <div className="text-[11px] text-cream-dim uppercase tracking-wide">FastMCP import</div>
            <div className="mt-1">
              <StatusChip value={Boolean(status?.fastmcp_available)} />
            </div>
          </div>
          <div className="rounded-md border border-border/70 bg-surface-light px-3 py-2">
            <div className="text-[11px] text-cream-dim uppercase tracking-wide">ASGI app ready</div>
            <div className="mt-1">
              <StatusChip value={Boolean(status?.asgi_app_ready)} />
            </div>
          </div>
          <div className="rounded-md border border-border/70 bg-surface-light px-3 py-2">
            <div className="text-[11px] text-cream-dim uppercase tracking-wide">Server initialized</div>
            <div className="mt-1">
              <StatusChip value={Boolean(status?.server_initialized)} />
            </div>
          </div>
          <div className="rounded-md border border-border/70 bg-surface-light px-3 py-2">
            <div className="text-[11px] text-cream-dim uppercase tracking-wide">Session manager running</div>
            <div className="mt-1">
              <StatusChip value={Boolean(status?.session_manager_running)} />
            </div>
          </div>
          <div className="rounded-md border border-border/70 bg-surface-light px-3 py-2">
            <div className="text-[11px] text-cream-dim uppercase tracking-wide">Endpoint</div>
            <div className="mt-1 text-[11px] text-cream font-mono break-all">
              {status?.mcp_endpoint || 'Unavailable'}
            </div>
          </div>
        </div>

        {status?.import_error && (
          <div className="mt-3 text-[11px] text-danger bg-danger/10 border border-danger/20 rounded px-2 py-1.5">
            Import error: {status.import_error}
          </div>
        )}
        {status?.asgi_error && (
          <div className="mt-3 text-[11px] text-danger bg-danger/10 border border-danger/20 rounded px-2 py-1.5">
            ASGI error: {status.asgi_error}
          </div>
        )}
        {statusError && (
          <div className="mt-3 text-[11px] text-danger bg-danger/10 border border-danger/20 rounded px-2 py-1.5">
            Failed to load status: {statusError}
          </div>
        )}

        {probeResult && (
          <div className="mt-3 rounded-md border border-border/70 bg-surface-light px-3 py-2">
            <div className="text-[11px] text-cream-dim uppercase tracking-wide">Endpoint Probe</div>
            <div className="mt-1 text-[12px] text-cream">
              {probeResult.reachable
                ? `Reachable (${probeResult.status_code ?? 'n/a'})`
                : 'Unreachable'}
            </div>
            {probeResult.error && (
              <div className="mt-1 text-[11px] text-danger">{probeResult.error}</div>
            )}
            {probeResult.body_preview && (
              <pre className="mt-2 text-[10px] text-cream-faint font-mono whitespace-pre-wrap break-words border border-border/50 rounded px-2 py-1.5">
                {probeResult.body_preview}
              </pre>
            )}
          </div>
        )}

        <div className="mt-5 flex items-center justify-end gap-2">
          <button
            onClick={() => void loadStatus()}
            disabled={loadingStatus}
            className="px-3 py-1.5 rounded text-[11px] font-medium border border-border bg-surface-light text-cream hover:bg-surface-lighter disabled:opacity-40 disabled:cursor-not-allowed"
          >
            {loadingStatus ? 'Refreshing...' : 'Refresh Status'}
          </button>
          <button
            onClick={() => void handleProbe()}
            disabled={probeLoading}
            className="px-3 py-1.5 rounded text-[11px] font-medium border border-copper/30 bg-copper/15 text-copper hover:bg-copper/25 disabled:opacity-40 disabled:cursor-not-allowed"
          >
            {probeLoading ? 'Probing...' : 'Probe /mcp'}
          </button>
        </div>
      </div>
    </div>
  )
}
