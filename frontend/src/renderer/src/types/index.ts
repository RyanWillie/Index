// Domain types matching backend models

export interface Project {
  id: string
  name: string
  path: string
  status: 'indexing' | 'indexed' | 'analyzing' | 'ready' | 'error'
  created_at?: string
  updated_at?: string
  metadata?: Record<string, any>
}

export interface Component {
  id: string
  project_id: string
  name: string
  type: 'module' | 'class' | 'function' | 'method'
  file_path: string
  line_number?: number
  subsystem?: string
  layer?: string
  code_snippet?: string
  metadata?: Record<string, any>
  created_at?: string
}

export interface Relationship {
  id: string
  project_id: string
  source_id: string
  target_id: string
  type: 'imports' | 'contains' | 'calls' | 'inherits' | 'uses'
  metadata?: Record<string, any>
  created_at?: string
}

export interface Subsystem {
  name: string
  responsibility: string
  components: string[]
}

export interface Layer {
  name: string
  level: number
  components: string[]
}

export interface DataFlow {
  from_subsystem: string
  to_subsystem: string
  description: string
  data_type?: string
}

export interface Pattern {
  name: string
  description: string
  components: string[]
}

export interface SystemMetadata {
  id: string
  project_id: string
  subsystems: Subsystem[]
  layers: Layer[]
  data_flows: DataFlow[]
  patterns: Pattern[]
  concerns: string[]
  created_at?: string
}

export interface GraphData {
  components: Component[]
  relationships: Relationship[]
}

export interface ArchitecturalNode {
  id: string
  project_id: string
  name: string
  description: string
  node_type: 'subsystem' | 'service' | 'layer' | 'module_group'
  component_ids: string[]
  metadata: Record<string, any>
  created_at?: string
}

export interface ArchitecturalEdge {
  id: string
  project_id: string
  source_node_id: string
  target_node_id: string
  label: string
  description: string
  metadata?: Record<string, any>
  created_at?: string
}

export interface ArchitectureGraph {
  nodes: ArchitecturalNode[]
  edges: ArchitecturalEdge[]
}

export interface WebSocketMessage {
  type: string
  data: any
}

export interface IndexingProgress {
  progress: number
  phase: 'structural' | 'semantic' | 'architecture'
  message: string
}

export interface AgentActivityEntry {
  timestamp: number
  activity_type: 'analyze' | 'explore_start' | 'explore_result' | 'synthesize' | 'complete' | 'error'
  message: string
  iteration?: number
  requests?: { files: string[]; question: string }[]
  files?: string[]
  question?: string
  summary?: string
  is_error?: boolean
  node_names?: string[]
  total_explorations?: number
  total_iterations?: number
  edge_count?: number
  has_prior_explorations?: boolean
}

// React Flow types
export interface NodeData {
  component: Component
  label: string
  type: string
  subsystem?: string
  layer?: string
}

export interface EdgeData {
  relationship: Relationship
  type: string
}
