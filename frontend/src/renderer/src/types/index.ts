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
  type: 'module' | 'class' | 'struct' | 'function' | 'method' | 'namespace' | 'component' | 'interface' | 'type_alias' | 'hook' | 'enum'
  file_path: string
  line_number?: number
  language?: 'python' | 'typescript' | 'javascript' | 'cpp'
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
  type: 'imports' | 'contains' | 'calls' | 'inherits' | 'uses' | 'api_call' | 'ws_event' | 'type_contract'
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
  phase: 'structural' | 'semantic' | 'architecture' | 'cross_language'
  message: string
}

export interface AgentActivityEntry {
  timestamp: number
  activity_type:
    | 'analyze'
    | 'explore_start'
    | 'explore_result'
    | 'synthesize'
    | 'session_start'
    | 'persona'
    | 'mcp_call'
    | 'mcp_result'
    | 'drafting'
    | 'complete'
    | 'error'
  message: string
  provider_id?: 'codex' | 'claude' | string
  mcp_url?: string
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

export type ChatRole = 'user' | 'assistant' | 'system'

export interface ChatMessageMetadata {
  status?: 'pending' | 'streaming' | 'completed' | 'canceled' | 'error'
  request_id?: string
  proposal?: Record<string, any> | null
  proposal_id?: string
  proposal_status?: 'pending' | 'applied' | 'rejected'
  validation?: {
    valid: boolean
    issues: string[]
    warnings: string[]
  }
  spec_id?: string
  spec_title?: string
  usage?: {
    input_tokens: number
    output_tokens: number
  }
  mode?: 'sync' | 'stream'
  error?: string
  content_length?: number
  [key: string]: any
}

export interface ChatMessage {
  id: string
  project_id: string
  role: ChatRole
  content: string
  metadata: ChatMessageMetadata
  created_at?: string
}

export interface ChatHistoryResponse {
  messages: ChatMessage[]
  chat_enabled: boolean
  disabled_reason: string | null
}

export interface ChatStreamStartResponse {
  request_id: string
  user_message_id: string
  assistant_message_id: string
}

export interface ChatStreamStartedEvent {
  request_id: string
  user_message_id: string
  assistant_message_id: string
}

export interface ChatStreamChunkEvent {
  request_id: string
  assistant_message_id: string
  chunk: string
  content: string
}

export interface ChatStreamCompletedEvent {
  request_id: string
  assistant_message_id: string
  content: string
  proposal?: Record<string, any> | null
  usage?: {
    input_tokens: number
    output_tokens: number
  } | null
}

export interface ChatStreamCanceledEvent {
  request_id: string
  assistant_message_id: string
  content: string
}

export interface ChatStreamErrorEvent {
  request_id: string
  assistant_message_id: string
  error: string
}

export interface RuntimeProvider {
  id: 'codex' | 'claude' | string
  label: string
  available: boolean
  binary_path?: string | null
  reason?: string | null
}

export interface RuntimeProvidersResponse {
  providers: RuntimeProvider[]
  default_provider: string | null
}

export interface RuntimeSession {
  project_id: string
  provider_id: string | null
  has_session: boolean
  cli_session_id: string | null
  last_used_at: string | null
}

export interface MCPStatus {
  fastmcp_available: boolean
  server_initialized: boolean
  asgi_app_ready: boolean
  session_manager_running: boolean
  import_error: string | null
  asgi_error: string | null
  mcp_endpoint: string
}

export interface MCPProbeResult {
  reachable: boolean
  ok: boolean
  status_code: number | null
  body_preview: string | null
  error: string | null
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
