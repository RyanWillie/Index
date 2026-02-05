import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Node,
  Edge,
  useNodesState,
  useEdgesState,
  MarkerType,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useProjectStore } from '../stores/projectStore'
import type { Component, Relationship, ArchitecturalNode } from '../types'
import { getLayoutedElements, getLayeredLayout, getSubsystemLayout } from '../utils/layoutGraph'

// Warm subsystem palette
const SUBSYSTEM_COLORS: Record<string, string> = {
  'API': '#8a6e3a',
  'Services': '#4a7a6a',
  'Data': '#5a6e8a',
  'Database': '#5a6e8a',
  'Models': '#7a6a4a',
  'Config': '#5a5a58',
}

// Component type palette
const TYPE_COLORS: Record<string, string> = {
  'module': '#3a6a6a',
  'class': '#6b5b7a',
  'function': '#8a6e3a',
  'method': '#4a6a7a',
}

// Edge palette
const EDGE_COLORS: Record<string, string> = {
  'imports': '#c48a3f',
  'contains': '#6b5b7a',
  'calls': '#4a8a7a',
}

// Architectural node type palette
const ARCH_NODE_COLORS: Record<string, string> = {
  'subsystem': '#5a7a6a',
  'service': '#6b5b7a',
  'layer': '#7a6a4a',
  'module_group': '#4a6a7a',
}

const ARCH_EDGE_COLOR = '#c48a3f'

type LayoutType = 'hierarchical' | 'layered' | 'subsystem' | 'grid'

const LAYOUT_OPTIONS: { key: LayoutType; label: string; desc: string }[] = [
  { key: 'hierarchical', label: 'Hierarchy', desc: 'Dependency-based tree layout' },
  { key: 'subsystem', label: 'Subsystem', desc: 'Clustered by subsystem' },
  { key: 'layered', label: 'Layered', desc: 'Grouped by architectural layer' },
  { key: 'grid', label: 'Grid', desc: 'Simple uniform grid' },
]

export default function GraphView() {
  const {
    graphData,
    architectureGraph,
    viewMode,
    expandedNodeId,
    selectedComponent,
    selectedArchNode,
    selectComponent,
    selectArchNode,
    expandArchNode,
    collapseToArchView,
    setViewMode,
  } = useProjectStore()

  const [nodes, setNodes, onNodesChange] = useNodesState([])
  const [edges, setEdges, onEdgesChange] = useEdgesState([])
  const [layout, setLayout] = useState<LayoutType>('hierarchical')

  // ---- Architecture mode rendering ----
  useEffect(() => {
    if (viewMode !== 'architecture' || !architectureGraph || expandedNodeId) return

    const archNodes = architectureGraph.nodes
    const archEdges = architectureGraph.edges

    if (archNodes.length === 0) {
      setNodes([])
      setEdges([])
      return
    }

    const newNodes: Node[] = archNodes.map((node, index) => {
      const baseColor = ARCH_NODE_COLORS[node.node_type] || ARCH_NODE_COLORS['module_group']
      const isSelected = selectedArchNode?.id === node.id
      const componentCount = node.component_ids?.length || 0

      return {
        id: node.id,
        type: 'default',
        position: { x: 0, y: 0 },
        data: {
          label: (
            <div className="text-center font-body py-1">
              <div className="text-[10px] uppercase tracking-[0.12em] text-cream-dim/70 font-mono mb-1">
                {node.node_type.replace('_', ' ')}
              </div>
              <div className="font-display text-[15px] text-cream leading-tight mb-1">
                {node.name}
              </div>
              <div className="text-[11px] text-cream-dim/80 leading-snug max-w-[200px] font-light">
                {node.description.length > 80
                  ? node.description.slice(0, 80) + '...'
                  : node.description}
              </div>
              <div className="text-[10px] text-copper/80 mt-1.5 font-mono">
                {componentCount} component{componentCount !== 1 ? 's' : ''}
              </div>
            </div>
          ),
          archNode: node,
        },
        style: {
          background: baseColor,
          color: '#e4dfd8',
          border: isSelected ? '2px solid #c48a3f' : '1px solid rgba(255,255,255,0.08)',
          borderRadius: '10px',
          padding: '14px 18px',
          minWidth: '210px',
          maxWidth: '260px',
          fontSize: '12px',
          boxShadow: isSelected
            ? '0 0 20px rgba(196, 138, 63, 0.15)'
            : '0 2px 8px rgba(0,0,0,0.3)',
        },
      }
    })

    const newEdges: Edge[] = archEdges.map((edge) => ({
      id: edge.id,
      source: edge.source_node_id,
      target: edge.target_node_id,
      type: 'default',
      animated: true,
      style: { stroke: ARCH_EDGE_COLOR, strokeWidth: 2, opacity: 0.7 },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: ARCH_EDGE_COLOR,
        width: 18,
        height: 18,
      },
      label: edge.label,
      labelStyle: {
        fill: ARCH_EDGE_COLOR,
        fontSize: 10,
        fontFamily: '"JetBrains Mono", monospace',
        letterSpacing: '0.04em',
        opacity: 0.9,
      },
      labelBgStyle: {
        fill: '#0a0a0c',
        fillOpacity: 0.85,
      },
      labelBgPadding: [7, 4] as [number, number],
      labelBgBorderRadius: 4,
    }))

    // Use hierarchical layout for arch nodes
    const layoutedGraph = getLayoutedElements(newNodes, newEdges, 'TB')
    setNodes(layoutedGraph.nodes)
    setEdges(layoutedGraph.edges)
  }, [architectureGraph, viewMode, expandedNodeId, selectedArchNode, setNodes, setEdges])

  // ---- Components mode rendering ----
  useEffect(() => {
    const shouldRenderComponents =
      viewMode === 'components' || (viewMode === 'architecture' && expandedNodeId)

    if (!shouldRenderComponents || !graphData) {
      if (shouldRenderComponents) {
        setNodes([])
        setEdges([])
      }
      return
    }

    // Create nodes from components
    const newNodes: Node[] = graphData.components.map((component, index) => {
      const baseColor = component.subsystem
        ? SUBSYSTEM_COLORS[component.subsystem] || SUBSYSTEM_COLORS['Config']
        : TYPE_COLORS[component.type] || '#5a5a58'

      const isSelected = selectedComponent?.id === component.id

      return {
        id: component.id,
        type: 'default',
        position: { x: 0, y: 0 },
        data: {
          label: (
            <div className="text-center font-body">
              <div className="font-medium text-[12px] truncate max-w-[150px] text-cream">
                {component.name}
              </div>
              <div className="text-[10px] text-cream-dim mt-0.5 font-mono tracking-wider uppercase">
                {component.type}
              </div>
              {component.subsystem && (
                <div className="text-[9px] mt-1 px-1.5 py-0.5 bg-black/20 rounded-sm text-cream-dim font-light tracking-wide">
                  {component.subsystem}
                </div>
              )}
            </div>
          ),
          component,
        },
        style: {
          background: baseColor,
          color: '#e4dfd8',
          border: isSelected ? '2px solid #c48a3f' : '1px solid rgba(255,255,255,0.06)',
          borderRadius: '6px',
          padding: '10px 14px',
          minWidth: '170px',
          fontSize: '12px',
        },
      }
    })

    // Create edges from relationships
    const newEdges: Edge[] = graphData.relationships.map((relationship) => {
      const edgeColor = EDGE_COLORS[relationship.type] || '#4a8a7a'

      return {
        id: relationship.id,
        source: relationship.source_id,
        target: relationship.target_id,
        type: 'default',
        animated: relationship.type === 'imports',
        style: { stroke: edgeColor, strokeWidth: 1.5, opacity: 0.7 },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: edgeColor,
          width: 16,
          height: 16,
        },
        label: relationship.type,
        labelStyle: {
          fill: edgeColor,
          fontSize: 9,
          fontFamily: '"JetBrains Mono", monospace',
          letterSpacing: '0.05em',
          opacity: 0.8,
        },
        labelBgStyle: {
          fill: '#0a0a0c',
          fillOpacity: 0.8,
        },
        labelBgPadding: [6, 3] as [number, number],
        labelBgBorderRadius: 3,
      }
    })

    // Apply layout algorithm
    let layoutedGraph = { nodes: newNodes, edges: newEdges }

    switch (layout) {
      case 'hierarchical':
        layoutedGraph = getLayoutedElements(newNodes, newEdges, 'TB')
        break
      case 'layered':
        layoutedGraph = getLayeredLayout(newNodes, newEdges)
        break
      case 'subsystem':
        layoutedGraph = getSubsystemLayout(newNodes, newEdges)
        break
      case 'grid':
        const gridSize = Math.ceil(Math.sqrt(graphData.components.length))
        layoutedGraph.nodes = newNodes.map((node, index) => ({
          ...node,
          position: {
            x: (index % gridSize) * 250,
            y: Math.floor(index / gridSize) * 150,
          },
        }))
        break
    }

    setNodes(layoutedGraph.nodes)
    setEdges(layoutedGraph.edges)
  }, [graphData, selectedComponent, layout, viewMode, expandedNodeId, setNodes, setEdges])

  // Handle node click
  const onNodeClick = useCallback(
    (_event: React.MouseEvent, node: Node) => {
      if (viewMode === 'architecture' && !expandedNodeId) {
        // Architecture mode: select arch node
        const archNode = node.data.archNode as ArchitecturalNode
        if (archNode) {
          selectArchNode(archNode)
        }
      } else {
        // Components mode: select component
        const component = node.data.component as Component
        if (component) {
          selectComponent(component)
        }
      }
    },
    [viewMode, expandedNodeId, selectComponent, selectArchNode]
  )

  // Handle double-click for drill-down
  const onNodeDoubleClick = useCallback(
    (_event: React.MouseEvent, node: Node) => {
      if (viewMode === 'architecture' && !expandedNodeId) {
        const archNode = node.data.archNode as ArchitecturalNode
        if (archNode) {
          expandArchNode(archNode.id)
        }
      }
    },
    [viewMode, expandedNodeId, expandArchNode]
  )

  // Handle pane click (deselect)
  const onPaneClick = useCallback(() => {
    selectComponent(null)
    selectArchNode(null)
  }, [selectComponent, selectArchNode])

  // Check if we have any data to show
  const hasArchData = architectureGraph && architectureGraph.nodes.length > 0
  const hasGraphData = graphData && graphData.components.length > 0
  const showingComponents = viewMode === 'components' || expandedNodeId

  if (!hasArchData && !hasGraphData) {
    return (
      <div className="h-full w-full flex items-center justify-center">
        <div className="text-center opacity-0 animate-fade-in">
          <div className="font-display text-5xl text-copper/30 mb-6 italic">A</div>
          <h2 className="font-display text-2xl text-cream mb-2">No Project Loaded</h2>
          <p className="text-sm text-cream-dim font-light">
            Click &ldquo;Index Project&rdquo; to map your codebase
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="h-full w-full relative">
      {/* Top Bar: View Mode Toggle + Layout Selector */}
      <div className="absolute top-3 left-3 z-10 flex gap-2">
        {/* View Mode Toggle */}
        {hasArchData && (
          <div className="bg-surface/95 backdrop-blur-sm rounded-md p-2 border border-border">
            <div className="text-[9px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-1.5 px-1">
              View
            </div>
            <div className="flex gap-0.5">
              <button
                onClick={() => {
                  setViewMode('architecture')
                }}
                className={`px-2.5 py-1 text-[11px] rounded transition-all duration-200 ${
                  viewMode === 'architecture' && !expandedNodeId
                    ? 'bg-copper/20 text-copper border border-copper/25'
                    : 'text-cream-dim hover:text-cream hover:bg-surface-light border border-transparent'
                }`}
              >
                Architecture
              </button>
              <button
                onClick={() => setViewMode('components')}
                className={`px-2.5 py-1 text-[11px] rounded transition-all duration-200 ${
                  viewMode === 'components'
                    ? 'bg-copper/20 text-copper border border-copper/25'
                    : 'text-cream-dim hover:text-cream hover:bg-surface-light border border-transparent'
                }`}
              >
                Components
              </button>
            </div>
          </div>
        )}

        {/* Layout Selector (only in components mode) */}
        {showingComponents && (
          <div className="bg-surface/95 backdrop-blur-sm rounded-md p-2 border border-border">
            <div className="text-[9px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-1.5 px-1">
              Layout
            </div>
            <div className="flex gap-0.5">
              {LAYOUT_OPTIONS.map((opt) => (
                <button
                  key={opt.key}
                  onClick={() => setLayout(opt.key)}
                  className={`px-2.5 py-1 text-[11px] rounded transition-all duration-200 ${
                    layout === opt.key
                      ? 'bg-copper/20 text-copper border border-copper/25'
                      : 'text-cream-dim hover:text-cream hover:bg-surface-light border border-transparent'
                  }`}
                  title={opt.desc}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Back to Architecture button when drilled down */}
      {expandedNodeId && (
        <div className="absolute top-3 right-3 z-10">
          <button
            onClick={collapseToArchView}
            className="bg-surface/95 backdrop-blur-sm rounded-md px-3 py-2 border border-copper/30 text-[12px] text-copper hover:bg-copper/10 transition-all duration-200 flex items-center gap-2"
          >
            <span className="text-[14px]">&larr;</span>
            Back to Architecture
          </button>
        </div>
      )}

      {/* Architecture mode hint */}
      {viewMode === 'architecture' && !expandedNodeId && hasArchData && (
        <div className="absolute top-16 left-3 z-10 bg-surface/80 backdrop-blur-sm rounded-md px-3 py-1.5 border border-border/50">
          <span className="text-[10px] text-cream-dim font-light">
            Double-click a node to drill into its components
          </span>
        </div>
      )}

      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onNodeClick={onNodeClick}
        onNodeDoubleClick={onNodeDoubleClick}
        onPaneClick={onPaneClick}
        fitView
        attributionPosition="bottom-left"
      >
        <Background color="rgba(196, 138, 63, 0.04)" gap={24} size={1} />
        <Controls />
        <MiniMap
          nodeColor={(node) => {
            if (viewMode === 'architecture' && !expandedNodeId) {
              const archNode = node.data.archNode as ArchitecturalNode
              return archNode
                ? ARCH_NODE_COLORS[archNode.node_type] || '#5a5a58'
                : '#5a5a58'
            }
            const component = node.data.component as Component
            return component?.subsystem
              ? SUBSYSTEM_COLORS[component.subsystem] || '#5a5a58'
              : TYPE_COLORS[component?.type] || '#5a5a58'
          }}
        />
      </ReactFlow>

      {/* Legend */}
      <div className="absolute bottom-3 right-3 bg-surface/95 backdrop-blur-sm rounded-md p-3 border border-border max-w-[200px] opacity-0 animate-fade-in stagger-3">
        {viewMode === 'architecture' && !expandedNodeId ? (
          <>
            <h3 className="text-[9px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2">
              Architectural Blocks
            </h3>
            <div className="space-y-1">
              {Object.entries(ARCH_NODE_COLORS).map(([name, color]) => (
                <div key={name} className="flex items-center gap-2">
                  <div className="w-3 h-3 rounded-sm" style={{ backgroundColor: color }} />
                  <span className="text-[10px] text-cream-dim capitalize">
                    {name.replace('_', ' ')}
                  </span>
                </div>
              ))}
            </div>
          </>
        ) : graphData?.components.some(c => c.subsystem) ? (
          <>
            <h3 className="text-[9px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2">
              Subsystems
            </h3>
            <div className="space-y-1">
              {Object.entries(SUBSYSTEM_COLORS).map(([name, color]) => (
                <div key={name} className="flex items-center gap-2">
                  <div className="w-3 h-3 rounded-sm" style={{ backgroundColor: color }} />
                  <span className="text-[10px] text-cream-dim">{name}</span>
                </div>
              ))}
            </div>
          </>
        ) : (
          <>
            <h3 className="text-[9px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2">
              Types
            </h3>
            <div className="space-y-1">
              {Object.entries(TYPE_COLORS).map(([name, color]) => (
                <div key={name} className="flex items-center gap-2">
                  <div className="w-3 h-3 rounded-sm" style={{ backgroundColor: color }} />
                  <span className="text-[10px] text-cream-dim capitalize">{name}</span>
                </div>
              ))}
            </div>
          </>
        )}
        {showingComponents && (
          <div className="mt-2.5 pt-2 border-t border-border">
            <h3 className="text-[9px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-1.5">
              Edges
            </h3>
            <div className="space-y-1">
              {Object.entries(EDGE_COLORS).map(([name, color]) => (
                <div key={name} className="flex items-center gap-2">
                  <div className="w-3 h-[2px] rounded-full" style={{ backgroundColor: color }} />
                  <span className="text-[10px] text-cream-dim capitalize">{name}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
