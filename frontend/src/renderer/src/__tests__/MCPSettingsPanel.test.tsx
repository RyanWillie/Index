import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import MCPSettingsPanel from '../components/MCPSettingsPanel'
import { apiClient } from '../services/api'

describe('MCPSettingsPanel', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('loads and displays MCP status when opened', async () => {
    vi.spyOn(apiClient, 'getMcpStatus').mockResolvedValue({
      fastmcp_available: true,
      server_initialized: true,
      asgi_app_ready: true,
      session_manager_running: true,
      import_error: null,
      asgi_error: null,
      mcp_endpoint: 'http://127.0.0.1:8000/mcp',
    })

    render(<MCPSettingsPanel open={true} onClose={vi.fn()} />)

    expect(screen.getByText('MCP Server Status')).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByText('Running')).toBeInTheDocument()
    })
    expect(screen.getByText('http://127.0.0.1:8000/mcp')).toBeInTheDocument()
  })

  it('probes endpoint on button click', async () => {
    vi.spyOn(apiClient, 'getMcpStatus').mockResolvedValue({
      fastmcp_available: true,
      server_initialized: true,
      asgi_app_ready: true,
      session_manager_running: true,
      import_error: null,
      asgi_error: null,
      mcp_endpoint: 'http://127.0.0.1:8000/mcp',
    })
    const probe = vi.spyOn(apiClient, 'probeMcpEndpoint').mockResolvedValue({
      reachable: true,
      ok: false,
      status_code: 503,
      body_preview: null,
      error: null,
    })

    render(<MCPSettingsPanel open={true} onClose={vi.fn()} />)

    await waitFor(() => {
      expect(screen.getByText('Running')).toBeInTheDocument()
    })

    fireEvent.click(screen.getByRole('button', { name: 'Probe /mcp' }))

    await waitFor(() => {
      expect(probe).toHaveBeenCalledTimes(1)
    })
    expect(screen.getByText('Reachable (503)')).toBeInTheDocument()
  })
})
