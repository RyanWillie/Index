import { create } from 'zustand'
import type {
  Project,
  GraphData,
  SystemMetadata,
  Component,
  ArchitectureGraph,
  ArchitecturalNode,
  AgentActivityEntry,
} from '../types'
import { apiClient } from '../services/api'

type ViewMode = 'architecture' | 'components'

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

  // Actions
  indexProject: (path: string, name?: string) => Promise<void>
  loadProject: (projectId: string) => Promise<void>
  loadGraph: (filters?: { component_type?: string; subsystem?: string; layer?: string }) => Promise<void>
  loadSystemMetadata: () => Promise<void>
  loadArchitecture: () => Promise<void>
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

export const useProjectStore = create<ProjectState>((set, get) => ({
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

  indexProject: async (path: string, name?: string) => {
    try {
      set({ isIndexing: true, indexingProgress: 0, agentActivityLog: [], showActivityLog: true })

      // Start indexing
      const project = await apiClient.indexProject(path, name)
      set({ currentProject: project })

      // Connect to WebSocket for progress updates
      console.log('Connecting to WebSocket for project:', project.id)
      apiClient.connectWebSocket(project.id, {
        onProgress: (data) => {
          console.log('Progress update:', data)
          set({
            indexingProgress: data.progress * 100,
            indexingPhase: data.phase,
            indexingMessage: data.message,
          })
        },
        onComplete: async (data) => {
          console.log('Indexing complete:', data)
          set({
            indexingProgress: 100,
            isIndexing: false,
            indexingMessage: 'Indexing complete!',
          })

          // Load graph, architecture, and metadata
          await get().loadGraph()
          await get().loadArchitecture()
          await get().loadSystemMetadata()

          // Update project status
          const updatedProject = await apiClient.getProject(project.id)
          set({ currentProject: updatedProject })

          apiClient.disconnectWebSocket()
        },
        onError: (data) => {
          console.error('Indexing error:', data)
          set({
            isIndexing: false,
            indexingMessage: `Error: ${data.error}`,
          })
          apiClient.disconnectWebSocket()
        },
        onActivity: (data) => {
          get().addAgentActivity(data)
        },
      })
    } catch (error) {
      console.error('Failed to index project:', error)
      set({ isIndexing: false })
      throw error
    }
  },

  loadProject: async (projectId: string) => {
    try {
      const project = await apiClient.getProject(projectId)
      set({ currentProject: project })

      // Load graph, architecture, and metadata
      await get().loadGraph()
      await get().loadArchitecture()
      await get().loadSystemMetadata()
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
      // Don't throw - metadata is optional
    }
  },

  loadArchitecture: async () => {
    const project = get().currentProject
    if (!project) return

    try {
      const archGraph = await apiClient.getArchitecture(project.id)
      set({
        architectureGraph: archGraph,
        // Default to architecture view if we have nodes
        viewMode: archGraph.nodes.length > 0 ? 'architecture' : 'components',
      })
    } catch (error) {
      console.error('Failed to load architecture:', error)
      // Non-fatal: fall back to components view
      set({ viewMode: 'components' })
    }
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
    })
  },
}))
