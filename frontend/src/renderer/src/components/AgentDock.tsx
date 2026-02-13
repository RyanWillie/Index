import { useState } from 'react'
import ChatPanel from './ChatPanel'
import ActivityLog from './ActivityLog'
import TerminalPanel from './TerminalPanel'
import { useProjectStore } from '../stores/projectStore'

type DockTab = 'chat' | 'activity' | 'terminal'

export default function AgentDock() {
  const [tab, setTab] = useState<DockTab>('chat')
  const activityCount = useProjectStore((state) => state.agentActivityLog.length)
  const isIndexing = useProjectStore((state) => state.isIndexing)

  return (
    <div className="h-[320px] flex flex-col bg-surface border-t border-border">
      <div className="h-10 flex items-center px-3 gap-2 border-b border-border bg-surface-light">
        <button
          onClick={() => setTab('chat')}
          className={`px-2.5 py-1 text-[11px] rounded border transition-colors ${
            tab === 'chat'
              ? 'bg-copper/15 border-copper/30 text-copper'
              : 'bg-obsidian/50 border-border/60 text-cream-faint hover:text-cream-dim'
          }`}
        >
          Chat
        </button>
        <button
          onClick={() => setTab('activity')}
          className={`px-2.5 py-1 text-[11px] rounded border transition-colors flex items-center gap-1.5 ${
            tab === 'activity'
              ? 'bg-copper/15 border-copper/30 text-copper'
              : 'bg-obsidian/50 border-border/60 text-cream-faint hover:text-cream-dim'
          }`}
        >
          Activity
          <span className="text-[10px] font-mono">{activityCount}</span>
          {isIndexing && <span className="w-1.5 h-1.5 rounded-full bg-copper animate-pulse" />}
        </button>
        <button
          onClick={() => setTab('terminal')}
          className={`px-2.5 py-1 text-[11px] rounded border transition-colors ${
            tab === 'terminal'
              ? 'bg-copper/15 border-copper/30 text-copper'
              : 'bg-obsidian/50 border-border/60 text-cream-faint hover:text-cream-dim'
          }`}
        >
          Terminal
        </button>
      </div>

      <div className="flex-1 min-h-0">
        <div className={`${tab === 'chat' ? 'h-full' : 'hidden'}`}>
          <ChatPanel />
        </div>
        <div className={`${tab === 'activity' ? 'h-full overflow-hidden' : 'hidden'}`}>
          <ActivityLog forceRender />
        </div>
        <div className={`${tab === 'terminal' ? 'h-full overflow-hidden' : 'hidden'}`}>
          <TerminalPanel />
        </div>
      </div>
    </div>
  )
}
