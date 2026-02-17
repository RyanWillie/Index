import { create } from 'zustand'
import type {
  Project,
  GraphData,
  SystemMetadata,
  Component,
  ArchitectureGraph,
  ArchitecturalNode,
  AgentActivityEntry,
  ChatMessage,
  ChatMessageMetadata,
  RuntimeProvider,
  RuntimeSession,
} from '../types'
import { apiClient } from '../services/api'

type ViewMode = 'architecture' | 'components'

function upsertChatMessage(
  messages: ChatMessage[],
  incoming: ChatMessage
): ChatMessage[] {
  const index = messages.findIndex((message) => message.id === incoming.id)
  if (index === -1) {
    return [...messages, incoming]
  }

  const next = [...messages]
  next[index] = {
    ...next[index],
    ...incoming,
    metadata: {
      ...next[index].metadata,
      ...incoming.metadata,
    },
  }
  return next
}

function patchChatMessage(
  messages: ChatMessage[],
  messageId: string,
  patch: Partial<ChatMessage>
): ChatMessage[] {
  return messages.map((message) => {
    if (message.id !== messageId) return message
    return {
      ...message,
      ...patch,
      metadata: {
        ...message.metadata,
        ...(patch.metadata || {}),
      },
    }
  })
}

interface ProjectState {
  currentProject: Project | null
  graphData: GraphData | null
  systemMetadata: SystemMetadata | null
  selectedComponent: Component | null
  indexingProgress: number
  indexingPhase: string
  indexingMessage: string
  isIndexing: boolean

  // Architecture view state
  architectureGraph: ArchitectureGraph | null
  viewMode: ViewMode
  expandedNodeId: string | null
  selectedArchNode: ArchitecturalNode | null

  // Agent activity log
  agentActivityLog: AgentActivityEntry[]
  showActivityLog: boolean

  // Chat state
  chatMessages: ChatMessage[]
  chatEnabled: boolean
  chatDisabledReason: string | null
  isChatStreaming: boolean
  activeChatRequestId: string | null
  activeAssistantMessageId: string | null
  chatError: string | null

  // Runtime selection/session state
  runtimeProviders: RuntimeProvider[]
  defaultRuntimeProvider: string | null
  runtimeSelectionRequired: boolean
  runtimeSession: RuntimeSession | null
  runtimeError: string | null

  // Actions
  loadRuntimeProviders: () => Promise<void>
  setDefaultRuntimeProvider: (providerId: string) => Promise<void>
  loadRuntimeSession: () => Promise<void>
  resetRuntimeSession: () => Promise<void>
  indexProject: (path: string, name?: string) => Promise<void>
  loadProject: (projectId: string) => Promise<void>
  loadGraph: (filters?: { component_type?: string; subsystem?: string; layer?: string }) => Promise<void>
  loadSystemMetadata: () => Promise<void>
  loadArchitecture: () => Promise<void>
  loadChatHistory: () => Promise<void>
  sendChatMessage: (message: string) => Promise<void>
  cancelChatResponse: () => void
  updateChatMessageMetadata: (
    messageId: string,
    metadata: ChatMessageMetadata
  ) => Promise<void>
  createProposalForMessage: (messageId: string) => Promise<void>
  applyProposalForMessage: (messageId: string) => Promise<void>
  rejectProposalForMessage: (messageId: string) => Promise<void>
  generateSpecForMessage: (messageId: string) => Promise<void>
  clearChatError: () => void
  expandArchNode: (nodeId: string) => Promise<void>
  collapseToArchView: () => void
  setViewMode: (mode: ViewMode) => void
  selectComponent: (component: Component | null) => void
  selectArchNode: (node: ArchitecturalNode | null) => void
  addAgentActivity: (entry: AgentActivityEntry) => void
  toggleActivityLog: () => void
  setIndexingProgress: (progress: number, phase: string, message: string) => void
  reset: () => void
}

export const useProjectStore = create<ProjectState>((set, get) => {
  const connectProjectWebSocket = (projectId: string) => {
    apiClient.connectWebSocket(projectId, {
      onProgress: (data) => {
        set({
          indexingProgress: data.progress * 100,
          indexingPhase: data.phase,
          indexingMessage: data.message,
        })
      },
      onComplete: async () => {
        set({
          indexingProgress: 100,
          isIndexing: false,
          indexingMessage: 'Indexing complete!',
        })

        try {
          await get().loadRuntimeProviders()
          await get().loadGraph()
          await get().loadArchitecture()
          await get().loadSystemMetadata()
          await get().loadChatHistory()
          await get().loadRuntimeSession()
          const project = get().currentProject
          if (project) {
            const updatedProject = await apiClient.getProject(project.id)
            set({ currentProject: updatedProject })
          }
        } catch (error) {
          console.error('Failed to refresh state after indexing:', error)
        }
      },
      onError: (data) => {
        set({
          isIndexing: false,
          indexingMessage: `Error: ${data.error}`,
        })
      },
      onActivity: (data) => {
        get().addAgentActivity(data)
      },
      onChatStreamStarted: (data) => {
        set({
          isChatStreaming: true,
          activeChatRequestId: data.request_id,
          activeAssistantMessageId: data.assistant_message_id,
          chatError: null,
        })
      },
      onChatStreamChunk: (data) => {
        set((state) => ({
          chatMessages: patchChatMessage(
            state.chatMessages,
            data.assistant_message_id,
            {
              content: data.content,
              metadata: {
                status: 'streaming',
                request_id: data.request_id,
              },
            }
          ),
        }))
      },
      onChatStreamCompleted: async (data) => {
        set((state) => ({
          chatMessages: patchChatMessage(
            state.chatMessages,
            data.assistant_message_id,
            {
              content: data.content,
              metadata: {
                status: 'completed',
                request_id: data.request_id,
                proposal: data.proposal || undefined,
                usage: data.usage || undefined,
              },
            }
          ),
          isChatStreaming: false,
          activeChatRequestId: null,
          activeAssistantMessageId: null,
        }))

        if (data.proposal) {
          try {
            await get().createProposalForMessage(data.assistant_message_id)
          } catch (error) {
            console.error('Failed to auto-create proposal:', error)
          }
        }
      },
      onChatStreamCanceled: (data) => {
        set((state) => ({
          chatMessages: patchChatMessage(
            state.chatMessages,
            data.assistant_message_id,
            {
              content: data.content,
              metadata: {
                status: 'canceled',
                request_id: data.request_id,
              },
            }
          ),
          isChatStreaming: false,
          activeChatRequestId: null,
          activeAssistantMessageId: null,
        }))
      },
      onChatStreamError: (data) => {
        set((state) => ({
          chatMessages: patchChatMessage(
            state.chatMessages,
            data.assistant_message_id,
            {
              metadata: {
                status: 'error',
                request_id: data.request_id,
                error: data.error,
              },
            }
          ),
          isChatStreaming: false,
          activeChatRequestId: null,
          activeAssistantMessageId: null,
          chatError: data.error,
        }))
      },
      onProposalApplied: async () => {
        await get().loadGraph()
        await get().loadArchitecture()
        await get().loadSystemMetadata()
        await get().loadRuntimeSession()
      },
    })
  }

  return {
    currentProject: null,
    graphData: null,
    systemMetadata: null,
    selectedComponent: null,
    indexingProgress: 0,
    indexingPhase: '',
    indexingMessage: '',
    isIndexing: false,
    architectureGraph: null,
    viewMode: 'architecture' as ViewMode,
    expandedNodeId: null,
    selectedArchNode: null,
    agentActivityLog: [],
    showActivityLog: false,
    chatMessages: [],
    chatEnabled: false,
    chatDisabledReason: 'Index a project to start chatting.',
    isChatStreaming: false,
    activeChatRequestId: null,
    activeAssistantMessageId: null,
    chatError: null,
    runtimeProviders: [],
    defaultRuntimeProvider: null,
    runtimeSelectionRequired: false,
    runtimeSession: null,
    runtimeError: null,

    loadRuntimeProviders: async () => {
      try {
        const payload = await apiClient.getRuntimeProviders()
        const hasAvailableProvider = payload.providers.some((provider) => provider.available)
        set({
          runtimeProviders: payload.providers,
          defaultRuntimeProvider: payload.default_provider,
          runtimeSelectionRequired: hasAvailableProvider && !payload.default_provider,
          runtimeError: null,
        })
      } catch (error) {
        const msg = error instanceof Error ? error.message : String(error)
        set({
          runtimeProviders: [],
          defaultRuntimeProvider: null,
          runtimeSelectionRequired: false,
          runtimeError: msg,
        })
      }
    },

    setDefaultRuntimeProvider: async (providerId: string) => {
      try {
        await apiClient.setDefaultRuntimeProvider(providerId)
        await get().loadRuntimeProviders()
        await get().loadChatHistory()
        const project = get().currentProject
        if (project) {
          await get().loadRuntimeSession()
        }
      } catch (error) {
        const msg = error instanceof Error ? error.message : String(error)
        set({ runtimeError: msg })
        throw error
      }
    },

    loadRuntimeSession: async () => {
      const project = get().currentProject
      if (!project) {
        set({ runtimeSession: null })
        return
      }
      try {
        const session = await apiClient.getRuntimeSession(project.id)
        set({ runtimeSession: session, runtimeError: null })
      } catch (error) {
        const msg = error instanceof Error ? error.message : String(error)
        set({ runtimeError: msg })
      }
    },

    resetRuntimeSession: async () => {
      const project = get().currentProject
      if (!project) return
      try {
        const session = await apiClient.resetRuntimeSession(project.id)
        set({ runtimeSession: session, runtimeError: null })
      } catch (error) {
        const msg = error instanceof Error ? error.message : String(error)
        set({ runtimeError: msg })
      }
    },

    indexProject: async (path: string, name?: string) => {
      try {
        await get().loadRuntimeProviders()
        set({
          isIndexing: true,
          indexingProgress: 0,
          agentActivityLog: [],
          showActivityLog: true,
          chatMessages: [],
          chatEnabled: false,
          chatDisabledReason: 'Chat is available after indexing completes.',
          chatError: null,
        })

        const { project, message } = await apiClient.indexProject(path, name)
        set({ currentProject: project })

        connectProjectWebSocket(project.id)

        if (project.status === 'indexed') {
          set({
            isIndexing: false,
            indexingProgress: 100,
            indexingMessage: message || 'Project already indexed.',
          })
          await get().loadGraph()
          await get().loadArchitecture()
          await get().loadSystemMetadata()
          await get().loadChatHistory()
          await get().loadRuntimeSession()
          return
        }

        if (message) {
          set({ indexingMessage: message })
        }
      } catch (error) {
        console.error('Failed to index project:', error)
        set({ isIndexing: false })
        throw error
      }
    },

    loadProject: async (projectId: string) => {
      try {
        await get().loadRuntimeProviders()
        const project = await apiClient.getProject(projectId)
        set({ currentProject: project, chatError: null })

        connectProjectWebSocket(project.id)
        await get().loadGraph()
        await get().loadArchitecture()
        await get().loadSystemMetadata()
        await get().loadChatHistory()
        await get().loadRuntimeSession()
      } catch (error) {
        console.error('Failed to load project:', error)
        throw error
      }
    },

    loadGraph: async (filters) => {
      const project = get().currentProject
      if (!project) return

      try {
        const graphData = await apiClient.getGraph(project.id, filters)
        set({ graphData })
      } catch (error) {
        console.error('Failed to load graph:', error)
        throw error
      }
    },

    loadSystemMetadata: async () => {
      const project = get().currentProject
      if (!project) return

      try {
        const metadata = await apiClient.getSystemMetadata(project.id)
        set({ systemMetadata: metadata })
      } catch (error) {
        console.error('Failed to load system metadata:', error)
      }
    },

    loadArchitecture: async () => {
      const project = get().currentProject
      if (!project) return

      try {
        const archGraph = await apiClient.getArchitecture(project.id)
        set({
          architectureGraph: archGraph,
          viewMode: archGraph.nodes.length > 0 ? 'architecture' : 'components',
        })
      } catch (error) {
        console.error('Failed to load architecture:', error)
        set({ viewMode: 'components' })
      }
    },

    loadChatHistory: async () => {
      const project = get().currentProject
      if (!project) return

      try {
        const payload = await apiClient.getChatHistory(project.id)
        set({
          chatMessages: payload.messages,
          chatEnabled: payload.chat_enabled,
          chatDisabledReason: payload.disabled_reason,
        })
      } catch (error) {
        console.error('Failed to load chat history:', error)
        set({
          chatEnabled: false,
          chatDisabledReason: String(error),
        })
      }
    },

    sendChatMessage: async (message: string) => {
      const text = message.trim()
      if (!text) return

      const state = get()
      const project = state.currentProject
      if (!project) {
        set({ chatError: 'No project selected.' })
        return
      }
      if (!state.chatEnabled) {
        set({ chatError: state.chatDisabledReason || 'Chat is currently unavailable.' })
        return
      }
      if (state.isChatStreaming) {
        set({ chatError: 'Wait for the current response to finish or stop it.' })
        return
      }

      const history = state.chatMessages
        .filter((entry) => entry.role === 'user' || entry.role === 'assistant')
        .map((entry) => ({
          role: entry.role as 'user' | 'assistant',
          content: entry.content,
        }))

      const context: Record<string, any> = {}
      if (state.selectedComponent) {
        context.selected_component = {
          id: state.selectedComponent.id,
          name: state.selectedComponent.name,
          type: state.selectedComponent.type,
          file_path: state.selectedComponent.file_path,
          subsystem: state.selectedComponent.subsystem,
          layer: state.selectedComponent.layer,
        }
      }
      if (state.selectedArchNode) {
        context.selected_arch_node = {
          id: state.selectedArchNode.id,
          name: state.selectedArchNode.name,
          node_type: state.selectedArchNode.node_type,
          description: state.selectedArchNode.description,
        }
      }

      try {
        set({ chatError: null })

        const streamInfo = await apiClient.startChatStream({
          project_id: project.id,
          message: text,
          history,
          context: Object.keys(context).length ? context : null,
        })

        const now = new Date().toISOString()
        const userMessage: ChatMessage = {
          id: streamInfo.user_message_id,
          project_id: project.id,
          role: 'user',
          content: text,
          metadata: { request_id: streamInfo.request_id },
          created_at: now,
        }
        const assistantPlaceholder: ChatMessage = {
          id: streamInfo.assistant_message_id,
          project_id: project.id,
          role: 'assistant',
          content: '',
          metadata: {
            status: 'streaming',
            request_id: streamInfo.request_id,
          },
          created_at: now,
        }

        set((current) => ({
          chatMessages: upsertChatMessage(
            upsertChatMessage(current.chatMessages, userMessage),
            assistantPlaceholder
          ),
          isChatStreaming: true,
          activeChatRequestId: streamInfo.request_id,
          activeAssistantMessageId: streamInfo.assistant_message_id,
        }))
      } catch (error) {
        const msg = error instanceof Error ? error.message : String(error)
        set({ chatError: msg })
        throw error
      }
    },

    cancelChatResponse: () => {
      const requestId = get().activeChatRequestId
      if (!requestId) return
      apiClient.sendWebSocketMessage({
        type: 'chat_cancel',
        data: { request_id: requestId },
      })
    },

    updateChatMessageMetadata: async (messageId, metadata) => {
      try {
        const updated = await apiClient.updateChatMessageMetadata(messageId, metadata)
        set((state) => ({
          chatMessages: upsertChatMessage(state.chatMessages, updated),
        }))
      } catch (error) {
        const msg = error instanceof Error ? error.message : String(error)
        set({ chatError: msg })
        throw error
      }
    },

    createProposalForMessage: async (messageId: string) => {
      const state = get()
      const project = state.currentProject
      const message = state.chatMessages.find((entry) => entry.id === messageId)
      const proposal = message?.metadata?.proposal
      if (!project || !message || !proposal) {
        return
      }

      try {
        const result = await apiClient.createProposal(project.id, proposal)
        await get().updateChatMessageMetadata(messageId, {
          proposal_id: result.proposal.id,
          proposal_status: result.proposal.status,
          validation: result.validation,
        })
      } catch (error) {
        const msg = error instanceof Error ? error.message : String(error)
        set({ chatError: msg })
      }
    },

    applyProposalForMessage: async (messageId: string) => {
      const state = get()
      const proposalId = state.chatMessages.find(
        (message) => message.id === messageId
      )?.metadata?.proposal_id
      if (!proposalId) return

      try {
        await apiClient.applyProposal(proposalId)
        await get().updateChatMessageMetadata(messageId, {
          proposal_status: 'applied',
        })
        await get().loadGraph()
        await get().loadArchitecture()
        await get().loadSystemMetadata()
      } catch (error) {
        const msg = error instanceof Error ? error.message : String(error)
        set({ chatError: msg })
      }
    },

    rejectProposalForMessage: async (messageId: string) => {
      const proposalId = get().chatMessages.find(
        (message) => message.id === messageId
      )?.metadata?.proposal_id
      if (!proposalId) return

      try {
        await apiClient.rejectProposal(proposalId)
        await get().updateChatMessageMetadata(messageId, {
          proposal_status: 'rejected',
        })
      } catch (error) {
        const msg = error instanceof Error ? error.message : String(error)
        set({ chatError: msg })
      }
    },

    generateSpecForMessage: async (messageId: string) => {
      const state = get()
      const project = state.currentProject
      const proposalId = state.chatMessages.find(
        (message) => message.id === messageId
      )?.metadata?.proposal_id
      if (!project || !proposalId) return

      try {
        const result = await apiClient.generateSpec(project.id, proposalId)
        await get().updateChatMessageMetadata(messageId, {
          spec_id: result.spec.id,
          spec_title: result.spec.title,
        })
      } catch (error) {
        const msg = error instanceof Error ? error.message : String(error)
        set({ chatError: msg })
      }
    },

    clearChatError: () => {
      set({ chatError: null })
    },

    expandArchNode: async (nodeId: string) => {
      const project = get().currentProject
      if (!project) return

      try {
        const data = await apiClient.getArchNodeComponents(project.id, nodeId)
        set({
          graphData: data,
          expandedNodeId: nodeId,
          selectedArchNode: null,
          selectedComponent: null,
        })
      } catch (error) {
        console.error('Failed to expand architectural node:', error)
      }
    },

    collapseToArchView: () => {
      set({
        expandedNodeId: null,
        selectedComponent: null,
        viewMode: 'architecture',
      })
    },

    setViewMode: (mode: ViewMode) => {
      set({
        viewMode: mode,
        selectedComponent: null,
        selectedArchNode: null,
        expandedNodeId: null,
      })
    },

    selectComponent: (component) => {
      set({ selectedComponent: component, selectedArchNode: null })
    },

    selectArchNode: (node) => {
      set({ selectedArchNode: node, selectedComponent: null })
    },

    addAgentActivity: (entry) => {
      set((state) => ({
        agentActivityLog: [...state.agentActivityLog, entry],
      }))
    },

    toggleActivityLog: () => {
      set((state) => ({ showActivityLog: !state.showActivityLog }))
    },

    setIndexingProgress: (progress, phase, message) => {
      set({ indexingProgress: progress, indexingPhase: phase, indexingMessage: message })
    },

    reset: () => {
      apiClient.disconnectWebSocket()
      set({
        currentProject: null,
        graphData: null,
        systemMetadata: null,
        selectedComponent: null,
        indexingProgress: 0,
        indexingPhase: '',
        indexingMessage: '',
        isIndexing: false,
        architectureGraph: null,
        viewMode: 'architecture' as ViewMode,
        expandedNodeId: null,
        selectedArchNode: null,
        agentActivityLog: [],
        showActivityLog: false,
        chatMessages: [],
        chatEnabled: false,
        chatDisabledReason: 'Index a project to start chatting.',
        isChatStreaming: false,
        activeChatRequestId: null,
        activeAssistantMessageId: null,
        chatError: null,
        runtimeProviders: [],
        defaultRuntimeProvider: null,
        runtimeSelectionRequired: false,
        runtimeSession: null,
        runtimeError: null,
      })
    },
  }
})
