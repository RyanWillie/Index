import { useProjectStore } from '../stores/projectStore'

interface TopBarProps {
  onToggleSidePanel: () => void
  onToggleDetailPanel: () => void
}

export default function TopBar({ onToggleSidePanel, onToggleDetailPanel }: TopBarProps) {
  const {
    currentProject,
    isIndexing,
    indexingProgress,
    indexingMessage,
    indexProject,
  } = useProjectStore()

  const handleIndexProject = async () => {
    if (!window.electron) {
      alert('This feature is only available in Electron')
      return
    }

    const path = await window.electron.selectDirectory()
    if (path) {
      const name = path.split('/').pop() || 'Unnamed Project'
      await indexProject(path, name)
    }
  }

  return (
    <div className="h-12 bg-surface border-b border-border flex items-center pl-20 pr-5 gap-5 animate-slide-down">
      {/* Brand */}
      <div className="flex items-center gap-3">
        <div className="w-7 h-7 rounded bg-gradient-to-br from-copper to-copper-dim flex items-center justify-center">
          <span className="font-display text-sm text-obsidian font-normal leading-none" style={{ paddingTop: '2px' }}>
            A
          </span>
        </div>
        <h1 className="font-display text-lg text-cream tracking-wide">
          Architecture
        </h1>
      </div>

      <div className="h-5 w-px bg-border" />

      {/* Project Info */}
      {currentProject && (
        <div className="flex items-center gap-3 opacity-0 animate-fade-in stagger-1">
          <span className="text-xs text-cream-dim font-light tracking-wider uppercase">
            Project
          </span>
          <span className="text-sm font-medium text-cream">{currentProject.name}</span>
          <span
            className={`px-2 py-0.5 text-[10px] font-mono font-medium tracking-wider uppercase rounded-sm ${
              currentProject.status === 'indexed'
                ? 'bg-success/15 text-success'
                : currentProject.status === 'indexing'
                ? 'bg-copper/15 text-copper'
                : 'bg-danger/15 text-danger'
            }`}
          >
            {currentProject.status}
          </span>
        </div>
      )}

      {/* Indexing Progress */}
      {isIndexing && (
        <div className="flex-1 max-w-sm opacity-0 animate-fade-in stagger-2">
          <div className="flex items-center gap-3 mb-1.5">
            <span className="text-[11px] text-cream-dim font-light">{indexingMessage}</span>
            <span className="text-[10px] font-mono text-copper tabular-nums">
              {Math.round(indexingProgress)}%
            </span>
          </div>
          <div className="h-[3px] bg-surface-lighter rounded-full overflow-hidden">
            <div
              className="h-full progress-fill rounded-full transition-all duration-500 ease-out"
              style={{ width: `${indexingProgress}%` }}
            />
          </div>
        </div>
      )}

      <div className="flex-1" />

      {/* Actions */}
      <div className="flex items-center gap-2">
        <button
          onClick={handleIndexProject}
          disabled={isIndexing}
          className="px-4 py-1.5 bg-copper/15 text-copper hover:bg-copper/25 disabled:bg-surface-lighter disabled:text-cream-faint disabled:cursor-not-allowed rounded text-xs font-medium tracking-wide transition-all duration-200 border border-copper/20 hover:border-copper/40 disabled:border-transparent glow-hover"
        >
          {isIndexing ? 'Indexing...' : 'Index Project'}
        </button>

        <div className="h-5 w-px bg-border" />

        <button
          onClick={onToggleSidePanel}
          className="p-1.5 text-cream-dim hover:text-copper rounded transition-colors duration-200"
          title="Toggle Side Panel"
        >
          <svg className="w-[18px] h-[18px]" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 6.75h16.5M3.75 12h16.5m-16.5 5.25h16.5" />
          </svg>
        </button>

        <button
          onClick={onToggleDetailPanel}
          className="p-1.5 text-cream-dim hover:text-copper rounded transition-colors duration-200"
          title="Toggle Detail Panel"
        >
          <svg className="w-[18px] h-[18px]" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M11.25 11.25l.041-.02a.75.75 0 011.063.852l-.708 2.836a.75.75 0 001.063.853l.041-.021M21 12a9 9 0 11-18 0 9 9 0 0118 0zm-9-3.75h.008v.008H12V8.25z" />
          </svg>
        </button>
      </div>
    </div>
  )
}
