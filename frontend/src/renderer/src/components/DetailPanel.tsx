import { useProjectStore } from '../stores/projectStore'

export default function DetailPanel() {
  const {
    selectedComponent,
    selectedArchNode,
    architectureGraph,
    graphData,
    expandArchNode,
    viewMode,
    expandedNodeId,
  } = useProjectStore()

  // Architecture node detail view
  if (selectedArchNode && viewMode === 'architecture' && !expandedNodeId) {
    return <ArchNodeDetail />
  }

  // Component detail view
  if (selectedComponent) {
    return <ComponentDetail />
  }

  return null
}

function ArchNodeDetail() {
  const { selectedArchNode, architectureGraph, expandArchNode } = useProjectStore()

  if (!selectedArchNode || !architectureGraph) return null

  const node = selectedArchNode
  const componentCount = node.component_ids?.length || 0

  // Find incoming and outgoing architectural edges
  const incomingEdges = architectureGraph.edges.filter(
    (e) => e.target_node_id === node.id
  )
  const outgoingEdges = architectureGraph.edges.filter(
    (e) => e.source_node_id === node.id
  )

  // Build a name lookup for edge labels
  const nodeNameById: Record<string, string> = {}
  for (const n of architectureGraph.nodes) {
    nodeNameById[n.id] = n.name
  }

  const nodeTypeColors: Record<string, string> = {
    subsystem: 'bg-sage/15 text-sage-bright',
    service: 'bg-lavender/15 text-lavender-bright',
    layer: 'bg-copper/15 text-copper-bright',
    module_group: 'bg-sage/15 text-sage',
  }

  return (
    <div className="p-5 space-y-5">
      {/* Node Header */}
      <div className="opacity-0 animate-fade-in stagger-1">
        <div className="flex flex-wrap items-center gap-1.5 mb-3">
          <span
            className={`px-2 py-0.5 text-[10px] font-mono font-medium tracking-wider uppercase rounded-sm ${
              nodeTypeColors[node.node_type] || 'bg-surface-light text-cream-dim'
            }`}
          >
            {node.node_type.replace('_', ' ')}
          </span>
        </div>
        <h2 className="font-display text-xl text-cream break-words leading-tight">
          {node.name}
        </h2>
        <p className="text-[12px] text-cream-dim mt-2 font-light leading-relaxed">
          {node.description}
        </p>
      </div>

      <div className="divider-copper" />

      {/* Components Count + Explore Button */}
      <div className="opacity-0 animate-fade-in stagger-2">
        <h3 className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2">
          Components
          <span className="ml-2 font-mono text-cream-faint">{componentCount}</span>
        </h3>
        <button
          onClick={() => expandArchNode(node.id)}
          className="w-full mt-1 px-3 py-2 bg-copper/10 border border-copper/20 rounded-md text-[12px] text-copper hover:bg-copper/15 transition-all duration-200"
        >
          Explore {componentCount} component{componentCount !== 1 ? 's' : ''} &rarr;
        </button>
      </div>

      <div className="divider-copper" />

      {/* Architectural Edges */}
      <div className="opacity-0 animate-fade-in stagger-3">
        <h3 className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2">
          Relationships
          <span className="ml-2 font-mono text-cream-faint">
            {incomingEdges.length + outgoingEdges.length}
          </span>
        </h3>

        {/* Incoming */}
        {incomingEdges.length > 0 && (
          <div className="mb-3">
            <div className="text-[10px] text-cream-faint tracking-wide mb-1.5">Incoming</div>
            <div className="space-y-1">
              {incomingEdges.map((edge) => (
                <div
                  key={edge.id}
                  className="flex items-center gap-2 text-[11px] bg-surface-light border border-border/30 rounded-md px-2.5 py-1.5 glow-hover"
                  title={edge.description}
                >
                  <span className="font-mono text-[10px] text-sage">{edge.label}</span>
                  <span className="text-cream-faint">&larr;</span>
                  <span className="truncate text-cream-dim font-light">
                    {nodeNameById[edge.source_node_id] || 'Unknown'}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Outgoing */}
        {outgoingEdges.length > 0 && (
          <div>
            <div className="text-[10px] text-cream-faint tracking-wide mb-1.5">Outgoing</div>
            <div className="space-y-1">
              {outgoingEdges.map((edge) => (
                <div
                  key={edge.id}
                  className="flex items-center gap-2 text-[11px] bg-surface-light border border-border/30 rounded-md px-2.5 py-1.5 glow-hover"
                  title={edge.description}
                >
                  <span className="font-mono text-[10px] text-copper">{edge.label}</span>
                  <span className="text-cream-faint">&rarr;</span>
                  <span className="truncate text-cream-dim font-light">
                    {nodeNameById[edge.target_node_id] || 'Unknown'}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {incomingEdges.length === 0 && outgoingEdges.length === 0 && (
          <div className="text-[12px] text-cream-faint font-light italic">No relationships</div>
        )}
      </div>

      {/* Metadata */}
      {node.metadata && Object.keys(node.metadata).length > 0 && (
        <>
          <div className="divider-copper" />
          <div className="opacity-0 animate-fade-in stagger-4">
            <h3 className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2">
              Details
            </h3>
            <div className="space-y-3">
              {node.metadata.patterns && node.metadata.patterns.length > 0 && (
                <div>
                  <div className="text-[10px] text-cream-faint tracking-wide mb-1.5">Patterns</div>
                  <div className="flex flex-wrap gap-1.5">
                    {node.metadata.patterns.map((pattern: string, i: number) => (
                      <span
                        key={i}
                        className="px-2 py-0.5 bg-lavender/10 border border-lavender/15 text-[11px] font-mono text-lavender-bright rounded-sm"
                      >
                        {pattern}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {node.metadata.concerns && node.metadata.concerns.length > 0 && (
                <div>
                  <div className="text-[10px] text-cream-faint tracking-wide mb-1.5">Concerns</div>
                  <div className="flex flex-wrap gap-1.5">
                    {node.metadata.concerns.map((concern: string, i: number) => (
                      <span
                        key={i}
                        className="px-2 py-0.5 bg-copper/10 border border-copper/15 text-[11px] font-mono text-copper rounded-sm"
                      >
                        {concern}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {node.metadata.entry_points && node.metadata.entry_points.length > 0 && (
                <div>
                  <div className="text-[10px] text-cream-faint tracking-wide mb-1.5">
                    Entry Points
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {node.metadata.entry_points.map((ep: string, i: number) => (
                      <span
                        key={i}
                        className="px-2 py-0.5 bg-sage/10 border border-sage/15 text-[11px] font-mono text-sage rounded-sm"
                      >
                        {ep}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  )
}

function ComponentDetail() {
  const { selectedComponent, graphData } = useProjectStore()

  if (!selectedComponent) return null

  // Find relationships for this component
  const relationships =
    graphData?.relationships.filter(
      (rel) =>
        rel.source_id === selectedComponent.id || rel.target_id === selectedComponent.id
    ) || []

  // Group relationships by type
  const incomingRelationships = relationships.filter(
    (rel) => rel.target_id === selectedComponent.id
  )
  const outgoingRelationships = relationships.filter(
    (rel) => rel.source_id === selectedComponent.id
  )

  const typeColors: Record<string, string> = {
    module: 'bg-sage/15 text-sage-bright',
    class: 'bg-lavender/15 text-lavender-bright',
    function: 'bg-copper/15 text-copper-bright',
    method: 'bg-sage/15 text-sage',
  }

  return (
    <div className="p-5 space-y-5">
      {/* Component Header */}
      <div className="opacity-0 animate-fade-in stagger-1">
        <div className="flex flex-wrap items-center gap-1.5 mb-3">
          <span
            className={`px-2 py-0.5 text-[10px] font-mono font-medium tracking-wider uppercase rounded-sm ${typeColors[selectedComponent.type] || 'bg-surface-light text-cream-dim'}`}
          >
            {selectedComponent.type}
          </span>
          {selectedComponent.subsystem && (
            <span className="px-2 py-0.5 bg-copper/10 text-copper text-[10px] font-mono tracking-wider rounded-sm">
              {selectedComponent.subsystem}
            </span>
          )}
          {selectedComponent.layer && (
            <span className="px-2 py-0.5 bg-sage/10 text-sage text-[10px] font-mono tracking-wider rounded-sm">
              {selectedComponent.layer}
            </span>
          )}
        </div>
        <h2 className="font-display text-xl text-cream break-words leading-tight">
          {selectedComponent.name}
        </h2>
        <p className="text-[11px] font-mono text-cream-faint mt-2 break-all">
          {selectedComponent.file_path}
          {selectedComponent.line_number && (
            <span className="text-copper">:{selectedComponent.line_number}</span>
          )}
        </p>
      </div>

      <div className="divider-copper" />

      {/* Code Snippet */}
      {selectedComponent.code_snippet && (
        <div className="opacity-0 animate-fade-in stagger-2">
          <h3 className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2">
            Preview
          </h3>
          <div className="bg-obsidian rounded-md p-3 overflow-x-auto border border-border/50">
            <pre className="text-[11px] leading-relaxed">
              <code className="font-mono text-cream-dim">
                {selectedComponent.code_snippet}
              </code>
            </pre>
          </div>
        </div>
      )}

      {/* Metadata */}
      {selectedComponent.metadata && Object.keys(selectedComponent.metadata).length > 0 && (
        <div className="opacity-0 animate-fade-in stagger-3">
          <h3 className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2">
            Details
          </h3>
          <div className="space-y-3">
            {selectedComponent.metadata.docstring && (
              <div>
                <div className="text-[10px] text-cream-faint tracking-wide mb-1">Docstring</div>
                <div className="text-[12px] text-cream-dim leading-relaxed font-light italic">
                  {selectedComponent.metadata.docstring}
                </div>
              </div>
            )}
            {selectedComponent.metadata.bases &&
              selectedComponent.metadata.bases.length > 0 && (
                <div>
                  <div className="text-[10px] text-cream-faint tracking-wide mb-1.5">
                    Inherits from
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {selectedComponent.metadata.bases.map(
                      (base: string, index: number) => (
                        <span
                          key={index}
                          className="px-2 py-0.5 bg-lavender/10 border border-lavender/15 text-[11px] font-mono text-lavender-bright rounded-sm"
                        >
                          {base}
                        </span>
                      )
                    )}
                  </div>
                </div>
              )}
            {selectedComponent.metadata.params &&
              selectedComponent.metadata.params.length > 0 && (
                <div>
                  <div className="text-[10px] text-cream-faint tracking-wide mb-1.5">
                    Parameters
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {selectedComponent.metadata.params.map(
                      (param: string, index: number) => (
                        <span
                          key={index}
                          className="px-2 py-0.5 bg-surface-light border border-border/50 text-[11px] font-mono text-cream-dim rounded-sm"
                        >
                          {param}
                        </span>
                      )
                    )}
                  </div>
                </div>
              )}
          </div>
        </div>
      )}

      <div className="divider-copper" />

      {/* Relationships */}
      <div className="opacity-0 animate-fade-in stagger-4">
        <h3 className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2">
          Relationships
          <span className="ml-2 font-mono text-cream-faint">{relationships.length}</span>
        </h3>

        {/* Incoming */}
        {incomingRelationships.length > 0 && (
          <div className="mb-3">
            <div className="text-[10px] text-cream-faint tracking-wide mb-1.5">Incoming</div>
            <div className="space-y-1">
              {incomingRelationships.map((rel) => {
                const source = graphData?.components.find((c) => c.id === rel.source_id)
                return (
                  <div
                    key={rel.id}
                    className="flex items-center gap-2 text-[11px] bg-surface-light border border-border/30 rounded-md px-2.5 py-1.5 glow-hover"
                  >
                    <span className="font-mono text-[10px] text-sage">{rel.type}</span>
                    <span className="text-cream-faint">&larr;</span>
                    <span className="truncate text-cream-dim font-light">
                      {source?.name || 'Unknown'}
                    </span>
                  </div>
                )
              })}
            </div>
          </div>
        )}

        {/* Outgoing */}
        {outgoingRelationships.length > 0 && (
          <div>
            <div className="text-[10px] text-cream-faint tracking-wide mb-1.5">Outgoing</div>
            <div className="space-y-1">
              {outgoingRelationships.map((rel) => {
                const target = graphData?.components.find((c) => c.id === rel.target_id)
                return (
                  <div
                    key={rel.id}
                    className="flex items-center gap-2 text-[11px] bg-surface-light border border-border/30 rounded-md px-2.5 py-1.5 glow-hover"
                  >
                    <span className="font-mono text-[10px] text-copper">{rel.type}</span>
                    <span className="text-cream-faint">&rarr;</span>
                    <span className="truncate text-cream-dim font-light">
                      {target?.name || 'Unknown'}
                    </span>
                  </div>
                )
              })}
            </div>
          </div>
        )}

        {relationships.length === 0 && (
          <div className="text-[12px] text-cream-faint font-light italic">No relationships</div>
        )}
      </div>
    </div>
  )
}
