import dagre from 'dagre'
import { Node, Edge } from '@xyflow/react'

export type LayoutDirection = 'TB' | 'LR' | 'BT' | 'RL'

type LayoutNodeComponent = {
  layer?: string
  subsystem?: string
}

function getComponentData(node: Node): LayoutNodeComponent | undefined {
  const data = node.data as { component?: LayoutNodeComponent } | undefined
  return data?.component
}

export function getLayoutedElements(
  nodes: Node[],
  edges: Edge[],
  direction: LayoutDirection = 'TB'
): { nodes: Node[]; edges: Edge[] } {
  const dagreGraph = new dagre.graphlib.Graph()
  dagreGraph.setDefaultEdgeLabel(() => ({}))

  // Configure the layout
  dagreGraph.setGraph({
    rankdir: direction,
    align: 'UL',
    nodesep: 100,
    ranksep: 150,
    marginx: 50,
    marginy: 50,
  })

  // Add nodes to dagre graph
  nodes.forEach((node) => {
    dagreGraph.setNode(node.id, { width: 180, height: 80 })
  })

  // Add edges to dagre graph
  edges.forEach((edge) => {
    dagreGraph.setEdge(edge.source, edge.target)
  })

  // Calculate the layout
  dagre.layout(dagreGraph)

  // Apply the calculated positions to our nodes
  const layoutedNodes = nodes.map((node) => {
    const nodeWithPosition = dagreGraph.node(node.id)
    return {
      ...node,
      position: {
        x: nodeWithPosition.x - 90, // Center the node (width/2)
        y: nodeWithPosition.y - 40, // Center the node (height/2)
      },
    }
  })

  return { nodes: layoutedNodes, edges }
}

export function getLayeredLayout(
  nodes: Node[],
  edges: Edge[]
): { nodes: Node[]; edges: Edge[] } {
  // Group nodes by layer if they have layer information
  const layeredNodes = new Map<string, Node[]>()
  const unlayeredNodes: Node[] = []

  nodes.forEach((node) => {
    const layer = getComponentData(node)?.layer
    if (layer) {
      if (!layeredNodes.has(layer)) {
        layeredNodes.set(layer, [])
      }
      layeredNodes.get(layer)!.push(node)
    } else {
      unlayeredNodes.push(node)
    }
  })

  // Sort layers by level if available
  const sortedLayers = Array.from(layeredNodes.entries()).sort((a, b) => {
    // Try to extract level from layer name or use alphabetical
    return a[0].localeCompare(b[0])
  })

  let yOffset = 50
  const layoutedNodes: Node[] = []

  // Layout each layer
  sortedLayers.forEach(([, layerNodes]) => {
    const nodesPerRow = Math.ceil(Math.sqrt(layerNodes.length))
    layerNodes.forEach((node, index) => {
      const row = Math.floor(index / nodesPerRow)
      const col = index % nodesPerRow

      layoutedNodes.push({
        ...node,
        position: {
          x: col * 250 + 100,
          y: yOffset + row * 120,
        },
      })
    })

    yOffset += Math.ceil(layerNodes.length / nodesPerRow) * 120 + 100
  })

  // Layout unlayered nodes at the bottom
  if (unlayeredNodes.length > 0) {
    const nodesPerRow = Math.ceil(Math.sqrt(unlayeredNodes.length))
    unlayeredNodes.forEach((node, index) => {
      const row = Math.floor(index / nodesPerRow)
      const col = index % nodesPerRow

      layoutedNodes.push({
        ...node,
        position: {
          x: col * 250 + 100,
          y: yOffset + row * 120,
        },
      })
    })
  }

  return { nodes: layoutedNodes, edges }
}

export function getSubsystemLayout(
  nodes: Node[],
  edges: Edge[]
): { nodes: Node[]; edges: Edge[] } {
  // Group nodes by subsystem
  const subsystemNodes = new Map<string, Node[]>()
  const ungroupedNodes: Node[] = []

  nodes.forEach((node) => {
    const subsystem = getComponentData(node)?.subsystem
    if (subsystem) {
      if (!subsystemNodes.has(subsystem)) {
        subsystemNodes.set(subsystem, [])
      }
      subsystemNodes.get(subsystem)!.push(node)
    } else {
      ungroupedNodes.push(node)
    }
  })

  const subsystems = Array.from(subsystemNodes.entries())
  const subsystemsPerRow = Math.ceil(Math.sqrt(subsystems.length))

  let layoutedNodes: Node[] = []

  // Layout each subsystem in a cluster
  subsystems.forEach(([, subsystemNodeList], subsystemIndex) => {
    const subsystemRow = Math.floor(subsystemIndex / subsystemsPerRow)
    const subsystemCol = subsystemIndex % subsystemsPerRow

    const baseX = subsystemCol * 600 + 100
    const baseY = subsystemRow * 400 + 100

    const nodesPerRow = Math.ceil(Math.sqrt(subsystemNodeList.length))

    subsystemNodeList.forEach((node, index) => {
      const row = Math.floor(index / nodesPerRow)
      const col = index % nodesPerRow

      layoutedNodes.push({
        ...node,
        position: {
          x: baseX + col * 200,
          y: baseY + row * 100,
        },
      })
    })
  })

  // Add ungrouped nodes at the bottom
  const baseY = Math.ceil(subsystems.length / subsystemsPerRow) * 400 + 100
  const nodesPerRow = Math.ceil(Math.sqrt(ungroupedNodes.length))

  ungroupedNodes.forEach((node, index) => {
    const row = Math.floor(index / nodesPerRow)
    const col = index % nodesPerRow

    layoutedNodes.push({
      ...node,
      position: {
        x: col * 250 + 100,
        y: baseY + row * 120,
      },
    })
  })

  return { nodes: layoutedNodes, edges }
}
