import { useState } from 'react'
import { useProjectStore } from '../stores/projectStore'

export default function SidePanel() {
  const { systemMetadata, graphData, loadGraph, chatDisabledReason } = useProjectStore()
  const [selectedSubsystem, setSelectedSubsystem] = useState<string | null>(null)
  const [selectedLayer, setSelectedLayer] = useState<string | null>(null)

  const handleSubsystemClick = async (subsystemName: string) => {
    const newSelection = selectedSubsystem === subsystemName ? null : subsystemName
    setSelectedSubsystem(newSelection)
    await loadGraph(newSelection ? { subsystem: newSelection } : undefined)
  }

  const handleLayerClick = async (layerName: string) => {
    const newSelection = selectedLayer === layerName ? null : layerName
    setSelectedLayer(newSelection)
    await loadGraph(newSelection ? { layer: newSelection } : undefined)
  }

  const handleReset = async () => {
    setSelectedSubsystem(null)
    setSelectedLayer(null)
    await loadGraph()
  }

  if (!graphData) {
    return (
      <div className="p-5 text-center text-cream-dim">
        <p className="text-sm font-light">No data available</p>
      </div>
    )
  }

  const hasSemanticAnalysis = systemMetadata && (
    systemMetadata.subsystems.length > 0 ||
    systemMetadata.layers.length > 0 ||
    systemMetadata.patterns.length > 0
  )
  const missingApiKey = (chatDisabledReason || '').includes('ANTHROPIC_API_KEY')

  return (
    <div className="p-4 space-y-5">
      {/* Project Stats */}
      <div className="opacity-0 animate-fade-in stagger-1">
        <h2 className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-3">
          Overview
        </h2>
        <div className="grid grid-cols-2 gap-2">
          <div className="bg-surface-light rounded-md p-3 border border-border/50">
            <div className="text-xl font-light text-cream tabular-nums font-mono">
              {graphData.components.length}
            </div>
            <div className="text-[10px] text-cream-dim mt-0.5 tracking-wide">components</div>
          </div>
          <div className="bg-surface-light rounded-md p-3 border border-border/50">
            <div className="text-xl font-light text-cream tabular-nums font-mono">
              {graphData.relationships.length}
            </div>
            <div className="text-[10px] text-cream-dim mt-0.5 tracking-wide">relationships</div>
          </div>
        </div>
      </div>

      <div className="divider-copper" />

      {/* No Semantic Analysis Warning */}
      {!hasSemanticAnalysis && (
        <div className="opacity-0 animate-fade-in stagger-2 bg-copper/5 border border-copper/15 rounded-md p-3">
          <div className="flex items-start gap-2.5">
            <div className="w-1 h-1 rounded-full bg-copper mt-1.5 animate-glow-pulse" />
            <div className="text-[11px] text-cream-dim leading-relaxed">
              <div className="font-medium text-copper mb-1">Semantic analysis unavailable</div>
              {missingApiKey ? (
                <div>
                  Set <code className="font-mono text-[10px] bg-obsidian/60 px-1.5 py-0.5 rounded text-copper-bright">ANTHROPIC_API_KEY</code>{' '}
                  in <code className="font-mono text-[10px] bg-obsidian/60 px-1.5 py-0.5 rounded text-cream-dim">backend/.env</code>,
                  then re-index the project to generate subsystem/layer metadata.
                </div>
              ) : (
                <div>
                  This project does not currently have subsystem/layer metadata. Re-index the project to regenerate semantic tags.
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Subsystems */}
      {systemMetadata && systemMetadata.subsystems.length > 0 && (
        <div className="opacity-0 animate-fade-in stagger-3">
          <h2 className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2.5">
            Subsystems
          </h2>
          <div className="space-y-1">
            {systemMetadata.subsystems.map((subsystem) => (
              <button
                key={subsystem.name}
                onClick={() => handleSubsystemClick(subsystem.name)}
                className={`w-full text-left px-3 py-2.5 rounded-md text-sm transition-all duration-200 border ${
                  selectedSubsystem === subsystem.name
                    ? 'bg-copper/15 border-copper/30 text-copper-bright'
                    : 'border-transparent hover:bg-surface-light hover:border-border/50'
                }`}
              >
                <div className="font-medium text-[13px]">{subsystem.name}</div>
                <div className="text-[11px] text-cream-dim mt-1 line-clamp-2 leading-relaxed font-light">
                  {subsystem.responsibility}
                </div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Layers */}
      {systemMetadata && systemMetadata.layers.length > 0 && (
        <div className="opacity-0 animate-fade-in stagger-4">
          <h2 className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2.5">
            Layers
          </h2>
          <div className="space-y-1">
            {systemMetadata.layers
              .sort((a, b) => a.level - b.level)
              .map((layer) => (
                <button
                  key={layer.name}
                  onClick={() => handleLayerClick(layer.name)}
                  className={`w-full text-left px-3 py-2 rounded-md text-sm transition-all duration-200 border ${
                    selectedLayer === layer.name
                      ? 'bg-sage/15 border-sage/30 text-sage-bright'
                      : 'border-transparent hover:bg-surface-light hover:border-border/50'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-[13px]">{layer.name}</span>
                    <span className="text-[9px] font-mono text-cream-faint bg-obsidian/40 px-1.5 py-0.5 rounded">
                      L{layer.level}
                    </span>
                  </div>
                </button>
              ))}
          </div>
        </div>
      )}

      {/* Patterns */}
      {systemMetadata && systemMetadata.patterns.length > 0 && (
        <div className="opacity-0 animate-fade-in stagger-5">
          <div className="divider-copper mb-5" />
          <h2 className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2.5">
            Patterns
          </h2>
          <div className="space-y-3">
            {systemMetadata.patterns.map((pattern, index) => (
              <div key={index} className="text-sm">
                <div className="font-medium text-[13px] text-lavender-bright">{pattern.name}</div>
                <div className="text-[11px] text-cream-dim mt-1 leading-relaxed font-light">
                  {pattern.description}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Concerns */}
      {systemMetadata && systemMetadata.concerns.length > 0 && (
        <div className="opacity-0 animate-fade-in stagger-6">
          <div className="divider-copper mb-5" />
          <h2 className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em] mb-2.5">
            Concerns
          </h2>
          <div className="space-y-2">
            {systemMetadata.concerns.map((concern, index) => (
              <div
                key={index}
                className="text-[11px] bg-danger/8 border border-danger/15 rounded-md p-2.5 text-cream-dim leading-relaxed"
              >
                {concern}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Reset Filter */}
      {(selectedSubsystem || selectedLayer) && (
        <button
          onClick={handleReset}
          className="w-full px-3 py-2 bg-surface-light hover:bg-surface-lighter border border-border/50 hover:border-copper/20 rounded-md text-xs text-cream-dim hover:text-copper transition-all duration-200"
        >
          Reset Filter
        </button>
      )}
    </div>
  )
}
