import type {
  Project,
  Component,
  Relationship,
  SystemMetadata,
  GraphData,
  ArchitectureGraph,
  WebSocketMessage,
  ChatHistoryResponse,
  ChatMessage,
  ChatMessageMetadata,
  ChatStreamStartResponse,
  RuntimeProvidersResponse,
  RuntimeSession,
  MCPStatus,
  MCPProbeResult,
} from '../types'

interface WebSocketCallbacks {
  onProgress?: (data: any) => void
  onComplete?: (data: any) => void
  onError?: (data: any) => void
  onActivity?: (data: any) => void
  onChatStreamStarted?: (data: any) => void
  onChatStreamChunk?: (data: any) => void
  onChatStreamCompleted?: (data: any) => void
  onChatStreamCanceled?: (data: any) => void
  onChatStreamError?: (data: any) => void
  onProposalApplied?: (data: any) => void
}

class ApiClient {
  private baseUrl = ''
  private ws: WebSocket | null = null
  private wsProjectId: string | null = null
  private wsCallbacks: WebSocketCallbacks = {}

  async initialize() {
    if (window.electron) {
      this.baseUrl = await window.electron.getBackendUrl()
    } else {
      this.baseUrl = 'http://127.0.0.1:8000'
    }
    console.log('API Client initialized with base URL:', this.baseUrl)
  }

  private async parseJsonOrThrow<T>(response: Response, fallback: string): Promise<T> {
    let payload: any = null
    try {
      payload = await response.json()
    } catch {
      payload = null
    }

    if (!response.ok) {
      const detail = payload?.detail || payload?.error || response.statusText || fallback
      throw new Error(String(detail))
    }

    return payload as T
  }

  // Projects
  async getRuntimeProviders(): Promise<RuntimeProvidersResponse> {
    const response = await fetch(`${this.baseUrl}/api/runtime/providers`)
    return await this.parseJsonOrThrow<RuntimeProvidersResponse>(
      response,
      'Failed to load runtime providers'
    )
  }

  async setDefaultRuntimeProvider(providerId: string): Promise<{ default_provider: string }> {
    const response = await fetch(`${this.baseUrl}/api/runtime/default-provider`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ provider_id: providerId }),
    })
    return await this.parseJsonOrThrow<{ default_provider: string }>(
      response,
      'Failed to set runtime provider'
    )
  }

  async getRuntimeSession(projectId: string): Promise<RuntimeSession> {
    const response = await fetch(`${this.baseUrl}/api/projects/${projectId}/runtime-session`)
    return await this.parseJsonOrThrow<RuntimeSession>(
      response,
      'Failed to load runtime session'
    )
  }

  async resetRuntimeSession(projectId: string): Promise<RuntimeSession> {
    const response = await fetch(
      `${this.baseUrl}/api/projects/${projectId}/runtime-session/reset`,
      {
        method: 'POST',
      }
    )
    return await this.parseJsonOrThrow<RuntimeSession>(
      response,
      'Failed to reset runtime session'
    )
  }

  async getMcpStatus(): Promise<MCPStatus> {
    const response = await fetch(`${this.baseUrl}/api/mcp/status`)
    return await this.parseJsonOrThrow<MCPStatus>(
      response,
      'Failed to load MCP status'
    )
  }

  async probeMcpEndpoint(): Promise<MCPProbeResult> {
    const payload = {
      jsonrpc: '2.0',
      id: 'mcp-ui-probe',
      method: 'initialize',
      params: {
        protocolVersion: '2024-11-05',
        capabilities: {},
        clientInfo: {
          name: 'index-ui',
          version: '1.0.0',
        },
      },
    }

    try {
      const response = await fetch(`${this.baseUrl}/mcp`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json, text/event-stream',
        },
        body: JSON.stringify(payload),
      })

      let bodyPreview: string | null = null
      try {
        const text = await response.text()
        bodyPreview = text ? text.slice(0, 240) : null
      } catch {
        bodyPreview = null
      }

      return {
        reachable: true,
        ok: response.ok,
        status_code: response.status,
        body_preview: bodyPreview,
        error: null,
      }
    } catch (error) {
      return {
        reachable: false,
        ok: false,
        status_code: null,
        body_preview: null,
        error: error instanceof Error ? error.message : String(error),
      }
    }
  }

  async indexProject(
    path: string,
    name?: string
  ): Promise<{ project: Project; message: string }> {
    const response = await fetch(`${this.baseUrl}/api/projects`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path, name }),
    })

    const data = await this.parseJsonOrThrow<{ project: Project; message: string }>(
      response,
      'Failed to index project'
    )
    return data
  }

  async getProject(projectId: string): Promise<Project> {
    const response = await fetch(`${this.baseUrl}/api/projects/${projectId}`)
    const data = await this.parseJsonOrThrow<{ project: Project }>(
      response,
      'Failed to get project'
    )
    return data.project
  }

  async getGraph(
    projectId: string,
    filters?: {
      component_type?: string
      subsystem?: string
      layer?: string
    }
  ): Promise<GraphData> {
    const params = new URLSearchParams()
    if (filters?.component_type) params.append('component_type', filters.component_type)
    if (filters?.subsystem) params.append('subsystem', filters.subsystem)
    if (filters?.layer) params.append('layer', filters.layer)

    const url = `${this.baseUrl}/api/projects/${projectId}/graph${
      params.toString() ? '?' + params.toString() : ''
    }`

    const response = await fetch(url)
    return await this.parseJsonOrThrow<GraphData>(response, 'Failed to get graph')
  }

  async getSystemMetadata(projectId: string): Promise<SystemMetadata | null> {
    const response = await fetch(
      `${this.baseUrl}/api/projects/${projectId}/system-metadata`
    )

    if (response.status === 404) {
      return null
    }

    const data = await this.parseJsonOrThrow<{ metadata: SystemMetadata }>(
      response,
      'Failed to get system metadata'
    )
    return data.metadata
  }

  // Architecture
  async getArchitecture(projectId: string): Promise<ArchitectureGraph> {
    const response = await fetch(
      `${this.baseUrl}/api/projects/${projectId}/architecture`
    )
    return await this.parseJsonOrThrow<ArchitectureGraph>(
      response,
      'Failed to get architecture'
    )
  }

  async getArchNodeComponents(
    projectId: string,
    nodeId: string
  ): Promise<GraphData> {
    const response = await fetch(
      `${this.baseUrl}/api/projects/${projectId}/architecture/${nodeId}/components`
    )
    return await this.parseJsonOrThrow<GraphData>(
      response,
      'Failed to get architectural node components'
    )
  }

  // Components
  async getComponent(
    componentId: string
  ): Promise<{ component: Component; relationships: Relationship[] }> {
    const response = await fetch(`${this.baseUrl}/api/components/${componentId}`)
    return await this.parseJsonOrThrow<{ component: Component; relationships: Relationship[] }>(
      response,
      'Failed to get component'
    )
  }

  // Chat
  async getChatHistory(projectId: string): Promise<ChatHistoryResponse> {
    const response = await fetch(`${this.baseUrl}/api/projects/${projectId}/chat-history`)
    return await this.parseJsonOrThrow<ChatHistoryResponse>(
      response,
      'Failed to load chat history'
    )
  }

  async startChatStream(payload: {
    project_id: string
    message: string
    history: { role: 'user' | 'assistant'; content: string }[]
    context?: Record<string, any> | null
  }): Promise<ChatStreamStartResponse> {
    const response = await fetch(`${this.baseUrl}/api/chat/stream/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })

    return await this.parseJsonOrThrow<ChatStreamStartResponse>(
      response,
      'Failed to start chat stream'
    )
  }

  async updateChatMessageMetadata(
    messageId: string,
    metadata: ChatMessageMetadata
  ): Promise<ChatMessage> {
    const response = await fetch(`${this.baseUrl}/api/chat/messages/${messageId}/metadata`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ metadata }),
    })

    const payload = await this.parseJsonOrThrow<{ message: ChatMessage }>(
      response,
      'Failed to update chat message metadata'
    )
    return payload.message
  }

  // Proposals
  async createProposal(
    projectId: string,
    proposal: Record<string, any>
  ): Promise<{ proposal: any; validation: any }> {
    const response = await fetch(`${this.baseUrl}/api/proposals`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_id: projectId, proposal }),
    })
    return await this.parseJsonOrThrow<{ proposal: any; validation: any }>(
      response,
      'Failed to create proposal'
    )
  }

  async applyProposal(
    proposalId: string,
    snapshotName = 'Before applying proposal'
  ): Promise<{ message: string }> {
    const response = await fetch(`${this.baseUrl}/api/proposals/${proposalId}/apply`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ snapshot_name: snapshotName }),
    })
    return await this.parseJsonOrThrow<{ message: string }>(
      response,
      'Failed to apply proposal'
    )
  }

  async rejectProposal(proposalId: string): Promise<{ message: string }> {
    const response = await fetch(`${this.baseUrl}/api/proposals/${proposalId}/reject`, {
      method: 'POST',
    })
    return await this.parseJsonOrThrow<{ message: string }>(
      response,
      'Failed to reject proposal'
    )
  }

  async generateSpec(
    projectId: string,
    proposalId: string
  ): Promise<{ spec: { id: string; title: string; content: string } }> {
    const response = await fetch(`${this.baseUrl}/api/specs/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_id: projectId, proposal_id: proposalId }),
    })
    return await this.parseJsonOrThrow<{ spec: { id: string; title: string; content: string } }>(
      response,
      'Failed to generate spec'
    )
  }

  // WebSocket
  connectWebSocket(projectId: string, callbacks: WebSocketCallbacks) {
    this.wsCallbacks = callbacks

    const canReuse =
      this.ws &&
      this.wsProjectId === projectId &&
      (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)
    if (canReuse) {
      return
    }

    if (this.ws) {
      this.ws.close()
      this.ws = null
    }

    const wsUrl = this.baseUrl.replace('http://', 'ws://').replace('https://', 'wss://')
    const fullWsUrl = `${wsUrl}/ws/${projectId}`
    this.wsProjectId = projectId

    this.ws = new WebSocket(fullWsUrl)

    this.ws.onopen = () => {
      console.log('✅ WebSocket connected:', fullWsUrl)
    }

    this.ws.onmessage = (event) => {
      try {
        const message: WebSocketMessage = JSON.parse(event.data)

        switch (message.type) {
          case 'indexing_progress':
            this.wsCallbacks.onProgress?.(message.data)
            break
          case 'indexing_complete':
            this.wsCallbacks.onComplete?.(message.data)
            break
          case 'indexing_error':
            this.wsCallbacks.onError?.(message.data)
            break
          case 'agent_activity':
            this.wsCallbacks.onActivity?.(message.data)
            break
          case 'chat_stream_started':
            this.wsCallbacks.onChatStreamStarted?.(message.data)
            break
          case 'chat_stream_chunk':
            this.wsCallbacks.onChatStreamChunk?.(message.data)
            break
          case 'chat_stream_completed':
            this.wsCallbacks.onChatStreamCompleted?.(message.data)
            break
          case 'chat_stream_canceled':
            this.wsCallbacks.onChatStreamCanceled?.(message.data)
            break
          case 'chat_stream_error':
            this.wsCallbacks.onChatStreamError?.(message.data)
            break
          case 'proposal_applied':
            this.wsCallbacks.onProposalApplied?.(message.data)
            break
          default:
            console.log('Unknown websocket message type:', message.type)
        }
      } catch (error) {
        console.error('Failed to parse websocket message:', error, event.data)
      }
    }

    this.ws.onerror = (error) => {
      console.error('❌ WebSocket error:', error)
    }

    this.ws.onclose = (event) => {
      console.log('WebSocket disconnected. Code:', event.code, 'Reason:', event.reason)
      this.ws = null
      this.wsProjectId = null
    }
  }

  sendWebSocketMessage(message: Record<string, any>) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      return
    }
    this.ws.send(JSON.stringify(message))
  }

  disconnectWebSocket() {
    if (this.ws) {
      this.ws.close()
      this.ws = null
      this.wsProjectId = null
    }
  }
}

export const apiClient = new ApiClient()
