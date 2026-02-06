import type {
  Project,
  Component,
  Relationship,
  SystemMetadata,
  GraphData,
  ArchitectureGraph,
  WebSocketMessage,
} from '../types'

class ApiClient {
  private baseUrl: string = ''
  private ws: WebSocket | null = null
  private wsCallbacks: Map<string, (data: any) => void> = new Map()

  async initialize() {
    // Get backend URL from Electron
    if (window.electron) {
      this.baseUrl = await window.electron.getBackendUrl()
    } else {
      this.baseUrl = 'http://127.0.0.1:8000'
    }
    console.log('API Client initialized with base URL:', this.baseUrl)
  }

  // Projects
  async indexProject(path: string, name?: string): Promise<Project> {
    const response = await fetch(`${this.baseUrl}/api/projects`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path, name }),
    })

    if (!response.ok) {
      throw new Error(`Failed to index project: ${response.statusText}`)
    }

    const data = await response.json()
    return data.project
  }

  async getProject(projectId: string): Promise<Project> {
    const response = await fetch(`${this.baseUrl}/api/projects/${projectId}`)

    if (!response.ok) {
      throw new Error(`Failed to get project: ${response.statusText}`)
    }

    const data = await response.json()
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

    if (!response.ok) {
      throw new Error(`Failed to get graph: ${response.statusText}`)
    }

    return await response.json()
  }

  async getSystemMetadata(projectId: string): Promise<SystemMetadata | null> {
    const response = await fetch(
      `${this.baseUrl}/api/projects/${projectId}/system-metadata`
    )

    if (response.status === 404) {
      return null
    }

    if (!response.ok) {
      throw new Error(`Failed to get system metadata: ${response.statusText}`)
    }

    const data = await response.json()
    return data.metadata
  }

  // Architecture
  async getArchitecture(projectId: string): Promise<ArchitectureGraph> {
    const response = await fetch(
      `${this.baseUrl}/api/projects/${projectId}/architecture`
    )

    if (!response.ok) {
      throw new Error(`Failed to get architecture: ${response.statusText}`)
    }

    return await response.json()
  }

  async getArchNodeComponents(
    projectId: string,
    nodeId: string
  ): Promise<GraphData> {
    const response = await fetch(
      `${this.baseUrl}/api/projects/${projectId}/architecture/${nodeId}/components`
    )

    if (!response.ok) {
      throw new Error(`Failed to get arch node components: ${response.statusText}`)
    }

    return await response.json()
  }

  // Components
  async getComponent(
    componentId: string
  ): Promise<{ component: Component; relationships: Relationship[] }> {
    const response = await fetch(`${this.baseUrl}/api/components/${componentId}`)

    if (!response.ok) {
      throw new Error(`Failed to get component: ${response.statusText}`)
    }

    return await response.json()
  }

  // WebSocket
  connectWebSocket(projectId: string, callbacks: {
    onProgress?: (data: any) => void
    onComplete?: (data: any) => void
    onError?: (data: any) => void
    onActivity?: (data: any) => void
  }) {
    if (this.ws) {
      console.log('Closing existing WebSocket connection')
      this.ws.close()
    }

    const wsUrl = this.baseUrl.replace('http://', 'ws://').replace('https://', 'wss://')
    const fullWsUrl = `${wsUrl}/ws/${projectId}`
    console.log('Connecting to WebSocket:', fullWsUrl)

    this.ws = new WebSocket(fullWsUrl)

    this.ws.onopen = () => {
      console.log('✅ WebSocket connected successfully')
    }

    this.ws.onmessage = (event) => {
      console.log('📨 WebSocket raw message:', event.data)
      try {
        const message: WebSocketMessage = JSON.parse(event.data)
        console.log('📨 WebSocket parsed message:', message)

        switch (message.type) {
          case 'indexing_progress':
            console.log('📊 Progress update:', message.data)
            callbacks.onProgress?.(message.data)
            break
          case 'indexing_complete':
            console.log('✅ Indexing complete:', message.data)
            callbacks.onComplete?.(message.data)
            break
          case 'indexing_error':
            console.error('❌ Indexing error:', message.data)
            callbacks.onError?.(message.data)
            break
          case 'agent_activity':
            callbacks.onActivity?.(message.data)
            break
          default:
            console.log('Unknown message type:', message.type)
        }
      } catch (error) {
        console.error('Failed to parse WebSocket message:', error, event.data)
      }
    }

    this.ws.onerror = (error) => {
      console.error('❌ WebSocket error:', error)
    }

    this.ws.onclose = (event) => {
      console.log('WebSocket disconnected. Code:', event.code, 'Reason:', event.reason)
      this.ws = null
    }
  }

  disconnectWebSocket() {
    if (this.ws) {
      this.ws.close()
      this.ws = null
    }
  }
}

export const apiClient = new ApiClient()
