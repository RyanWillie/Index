import { useEffect, useState } from 'react'
import TopBar from './components/TopBar'
import GraphView from './components/GraphView'
import SidePanel from './components/SidePanel'
import DetailPanel from './components/DetailPanel'
import AgentDock from './components/AgentDock'
import RuntimeSelector from './components/RuntimeSelector'
import MCPSettingsPanel from './components/MCPSettingsPanel'
import { useProjectStore } from './stores/projectStore'

function App() {
  const [showSidePanel, setShowSidePanel] = useState(true)
  const [showDetailPanel, setShowDetailPanel] = useState(true)
  const [showMcpSettings, setShowMcpSettings] = useState(false)
  const selectedComponent = useProjectStore((state) => state.selectedComponent)
  const selectedArchNode = useProjectStore((state) => state.selectedArchNode)
  const currentProject = useProjectStore((state) => state.currentProject)
  const loadRuntimeProviders = useProjectStore((state) => state.loadRuntimeProviders)
  const loadRuntimeSession = useProjectStore((state) => state.loadRuntimeSession)

  useEffect(() => {
    void loadRuntimeProviders()
  }, [loadRuntimeProviders])

  useEffect(() => {
    if (!currentProject) return

    void loadRuntimeSession()
    const timer = window.setInterval(() => {
      void loadRuntimeSession()
    }, 15000)

    return () => window.clearInterval(timer)
  }, [currentProject, loadRuntimeSession])

  return (
    <div className="h-screen w-screen flex flex-col bg-obsidian text-cream font-body">
      <TopBar
        onToggleSidePanel={() => setShowSidePanel(!showSidePanel)}
        onToggleDetailPanel={() => setShowDetailPanel(!showDetailPanel)}
        onOpenSettings={() => setShowMcpSettings(true)}
      />

      <div className="flex-1 flex overflow-hidden">
        {/* Side Panel */}
        {showSidePanel && (
          <div className="w-64 bg-surface border-r border-border overflow-y-auto animate-slide-in-left">
            <SidePanel />
          </div>
        )}

        {/* Graph View + Activity Log */}
        <div className="flex-1 flex flex-col min-w-0">
          <div className="flex-1 relative bg-dotgrid bg-contour">
            <GraphView />
          </div>
          <AgentDock />
        </div>

        {/* Detail Panel */}
        {showDetailPanel && (selectedComponent || selectedArchNode) && (
          <div className="w-96 bg-surface border-l border-border overflow-y-auto animate-slide-in-right">
            <DetailPanel />
          </div>
        )}
      </div>
      <RuntimeSelector />
      <MCPSettingsPanel
        open={showMcpSettings}
        onClose={() => setShowMcpSettings(false)}
      />
    </div>
  )
}

export default App
