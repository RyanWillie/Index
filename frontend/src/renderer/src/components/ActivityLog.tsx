import { useEffect, useRef } from 'react'
import { useProjectStore } from '../stores/projectStore'
import type { AgentActivityEntry } from '../types'

function ActivityIcon({ type }: { type: AgentActivityEntry['activity_type'] }) {
  const iconClass = 'w-3.5 h-3.5 flex-shrink-0'

  switch (type) {
    case 'analyze':
      return (
        <svg className={`${iconClass} text-lavender`} fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09z" />
        </svg>
      )
    case 'explore_start':
      return (
        <svg className={`${iconClass} text-copper`} fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m5.231 13.481L15 17.25m-4.5-15H5.625c-.621 0-1.125.504-1.125 1.125v16.5c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9zm3.75 11.625a2.625 2.625 0 11-5.25 0 2.625 2.625 0 015.25 0z" />
        </svg>
      )
    case 'explore_result':
      return (
        <svg className={`${iconClass} text-sage`} fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M9 12.75L11.25 15 15 9.75M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
      )
    case 'synthesize':
      return (
        <svg className={`${iconClass} text-copper-bright`} fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M3.75 6A2.25 2.25 0 016 3.75h2.25A2.25 2.25 0 0110.5 6v2.25a2.25 2.25 0 01-2.25 2.25H6a2.25 2.25 0 01-2.25-2.25V6zM3.75 15.75A2.25 2.25 0 016 13.5h2.25a2.25 2.25 0 012.25 2.25V18a2.25 2.25 0 01-2.25 2.25H6A2.25 2.25 0 013.75 18v-2.25zM13.5 6a2.25 2.25 0 012.25-2.25H18A2.25 2.25 0 0120.25 6v2.25A2.25 2.25 0 0118 10.5h-2.25a2.25 2.25 0 01-2.25-2.25V6zM13.5 15.75a2.25 2.25 0 012.25-2.25H18a2.25 2.25 0 012.25 2.25V18A2.25 2.25 0 0118 20.25h-2.25A2.25 2.25 0 0113.5 18v-2.25z" />
        </svg>
      )
    case 'session_start':
      return (
        <svg className={`${iconClass} text-copper`} fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M6.75 7.5h10.5M6.75 12h10.5m-10.5 4.5h6m-7.5 3h12A2.25 2.25 0 0020.25 17.25V6.75A2.25 2.25 0 0018 4.5H6A2.25 2.25 0 003.75 6.75v10.5A2.25 2.25 0 006 19.5z" />
        </svg>
      )
    case 'persona':
      return (
        <svg className={`${iconClass} text-lavender`} fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M16.5 10.5V6.75a4.5 4.5 0 10-9 0v3.75m9 0a4.5 4.5 0 01-9 0m9 0v5.25A2.25 2.25 0 0114.25 18h-4.5A2.25 2.25 0 017.5 15.75V10.5" />
        </svg>
      )
    case 'mcp_call':
      return (
        <svg className={`${iconClass} text-copper-bright`} fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M17.25 6.75L21 10.5m0 0l-3.75 3.75M21 10.5H3m3.75 6.75L3 13.5m0 0l3.75-3.75M3 13.5h18" />
        </svg>
      )
    case 'mcp_result':
      return (
        <svg className={`${iconClass} text-sage`} fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M9 12.75L11.25 15 15 9.75M3.75 12a8.25 8.25 0 0114.163-5.83M20.25 12a8.25 8.25 0 01-14.163 5.83" />
        </svg>
      )
    case 'drafting':
      return (
        <svg className={`${iconClass} text-copper`} fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 6v6l3.75 2.25M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
      )
    case 'complete':
      return (
        <svg className={`${iconClass} text-success`} fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M9 12.75L11.25 15 15 9.75M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
        </svg>
      )
    case 'error':
      return (
        <svg className={`${iconClass} text-danger`} fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z" />
        </svg>
      )
    default:
      return (
        <svg className={`${iconClass} text-cream-faint`} fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={1.5}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 6v6l3.75 2.25M12 3a9 9 0 100 18 9 9 0 000-18z" />
        </svg>
      )
  }
}

function ActivityEntry({ entry }: { entry: AgentActivityEntry }) {
  const time = new Date(entry.timestamp * 1000).toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })

  return (
    <div className="flex gap-2.5 py-1.5 opacity-0 animate-fade-in">
      <span className="text-[10px] font-mono text-cream-faint tabular-nums flex-shrink-0 pt-0.5">
        {time}
      </span>
      <ActivityIcon type={entry.activity_type} />
      <div className="flex-1 min-w-0">
        <div className="text-[11px] text-cream-dim leading-relaxed">
          {entry.message}
        </div>
        {entry.provider_id && (
          <div className="text-[10px] text-cream-faint font-mono mt-0.5">
            provider: {entry.provider_id}
          </div>
        )}
        {entry.mcp_url && (
          <div className="text-[10px] text-cream-faint font-mono mt-0.5 truncate">
            {entry.mcp_url}
          </div>
        )}

        {/* Explore requests — show files and questions */}
        {entry.activity_type === 'explore_start' && entry.requests && (
          <div className="mt-1 space-y-1">
            {entry.requests.map((req, i) => (
              <div key={i} className="flex gap-2 text-[10px]">
                <span className="font-mono text-copper flex-shrink-0">
                  {req.files.join(', ')}
                </span>
                <span className="text-cream-faint italic truncate">
                  {req.question}
                </span>
              </div>
            ))}
          </div>
        )}

        {/* Explore result — show file and summary */}
        {entry.activity_type === 'explore_result' && (
          <div className="mt-1">
            {entry.files && (
              <span className="text-[10px] font-mono text-sage mr-2">
                {entry.files.join(', ')}
              </span>
            )}
            {entry.summary && (
              <p className="text-[10px] text-cream-faint leading-relaxed mt-0.5 line-clamp-2">
                {entry.summary}
              </p>
            )}
          </div>
        )}

        {/* Complete — show discovered nodes */}
        {entry.activity_type === 'complete' && entry.node_names && (
          <div className="mt-1.5 flex flex-wrap gap-1">
            {entry.node_names.map((name, i) => (
              <span
                key={i}
                className="px-1.5 py-0.5 bg-sage/10 border border-sage/15 text-[10px] font-mono text-sage rounded-sm"
              >
                {name}
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

export default function ActivityLog({ forceRender = false }: { forceRender?: boolean }) {
  const { agentActivityLog, showActivityLog, isIndexing, toggleActivityLog } = useProjectStore()
  const scrollRef = useRef<HTMLDivElement>(null)
  const expanded = forceRender || showActivityLog

  // Auto-scroll to bottom on new entries
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [agentActivityLog.length])

  // Don't render if no activity and not indexing
  if (!forceRender && agentActivityLog.length === 0 && !isIndexing) return null

  return (
    <div className="border-t border-border bg-surface">
      {/* Header — always visible, acts as toggle */}
      {forceRender ? (
        <div className="w-full flex items-center justify-between px-4 py-2">
          <div className="flex items-center gap-2">
            <span className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em]">
              Agent Activity
            </span>
            <span className="text-[10px] font-mono text-cream-faint">
              {agentActivityLog.length}
            </span>
            {isIndexing && (
              <span className="w-1.5 h-1.5 rounded-full bg-copper animate-pulse" />
            )}
          </div>
        </div>
      ) : (
        <button
          onClick={toggleActivityLog}
          className="w-full flex items-center justify-between px-4 py-2 hover:bg-surface-light transition-colors duration-150"
        >
          <div className="flex items-center gap-2">
            <span className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em]">
              Agent Activity
            </span>
            <span className="text-[10px] font-mono text-cream-faint">
              {agentActivityLog.length}
            </span>
            {isIndexing && (
              <span className="w-1.5 h-1.5 rounded-full bg-copper animate-pulse" />
            )}
          </div>
          <svg
            className={`w-3.5 h-3.5 text-cream-faint transition-transform duration-200 ${showActivityLog ? 'rotate-180' : ''}`}
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
            strokeWidth={1.5}
          >
            <path strokeLinecap="round" strokeLinejoin="round" d="M4.5 15.75l7.5-7.5 7.5 7.5" />
          </svg>
        </button>
      )}

      {/* Scrollable log */}
      {expanded && (
        <div
          ref={scrollRef}
          className={`${forceRender ? 'h-[260px]' : 'max-h-48'} overflow-y-auto px-4 pb-3 space-y-0.5`}
        >
          {agentActivityLog.length === 0 ? (
            <div className="text-[11px] text-cream-faint italic py-2">
              No activity yet.
            </div>
          ) : (
            agentActivityLog.map((entry, i) => (
              <ActivityEntry key={i} entry={entry} />
            ))
          )}
        </div>
      )}
    </div>
  )
}
