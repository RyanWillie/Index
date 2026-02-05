import { useState } from 'react'
import TopBar from './components/TopBar'
import GraphView from './components/GraphView'
import SidePanel from './components/SidePanel'
import DetailPanel from './components/DetailPanel'
import { useProjectStore } from './stores/projectStore'

function App() {
  const [showSidePanel, setShowSidePanel] = useState(true)
  const [showDetailPanel, setShowDetailPanel] = useState(true)
  const selectedComponent = useProjectStore((state) => state.selectedComponent)

  return (
    <div className="h-screen w-screen flex flex-col bg-obsidian text-cream font-body">
      <TopBar
        onToggleSidePanel={() => setShowSidePanel(!showSidePanel)}
        onToggleDetailPanel={() => setShowDetailPanel(!showDetailPanel)}
      />

      <div className="flex-1 flex overflow-hidden">
        {/* Side Panel */}
        {showSidePanel && (
          <div className="w-64 bg-surface border-r border-border overflow-y-auto animate-slide-in-left">
            <SidePanel />
          </div>
        )}

        {/* Graph View */}
        <div className="flex-1 relative bg-dotgrid bg-contour">
          <GraphView />
        </div>

        {/* Detail Panel */}
        {showDetailPanel && selectedComponent && (
          <div className="w-96 bg-surface border-l border-border overflow-y-auto animate-slide-in-right">
            <DetailPanel />
          </div>
        )}
      </div>
    </div>
  )
}

export default App
