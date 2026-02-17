import { FormEvent, useEffect, useMemo, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { useProjectStore } from '../stores/projectStore'
import type { ChatMessage } from '../types'

function MessageBubble({ message }: { message: ChatMessage }) {
  const isUser = message.role === 'user'

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'} animate-fade-in`}>
      <div
        className={`max-w-[78%] rounded-md px-3 py-2 border text-[12px] leading-relaxed ${
          isUser
            ? 'bg-copper/15 border-copper/25 text-copper-bright'
            : 'bg-surface-light border-border/40 text-cream-dim'
        }`}
      >
        {isUser ? (
          <p className="whitespace-pre-wrap">{message.content}</p>
        ) : (
          <div className="prose prose-invert prose-p:my-1 prose-code:text-copper prose-code:before:content-none prose-code:after:content-none prose-pre:bg-obsidian prose-pre:border prose-pre:border-border/50 max-w-none">
            <ReactMarkdown>{message.content || '...'}</ReactMarkdown>
          </div>
        )}

        {message.role === 'assistant' && (
          <ProposalCard message={message} />
        )}
      </div>
    </div>
  )
}

function ProposalCard({ message }: { message: ChatMessage }) {
  const {
    createProposalForMessage,
    applyProposalForMessage,
    rejectProposalForMessage,
    generateSpecForMessage,
    isChatStreaming,
  } = useProjectStore()

  const metadata = message.metadata || {}
  const proposal = metadata.proposal
  const proposalId = metadata.proposal_id as string | undefined
  const proposalStatus = metadata.proposal_status as string | undefined
  const validation = metadata.validation as
    | { valid: boolean; issues: string[]; warnings: string[] }
    | undefined
  const specId = metadata.spec_id as string | undefined
  const specTitle = metadata.spec_title as string | undefined

  const hasProposal = Boolean(proposal)
  if (!hasProposal) {
    return null
  }

  const title = String(
    proposal?.feature_name || proposal?.name || proposal?.title || 'Architecture Proposal'
  )
  const description = String(proposal?.description || '')

  return (
    <div className="mt-3 border border-copper/25 bg-copper/5 rounded-md p-3">
      <div className="flex items-center justify-between gap-2">
        <div className="text-[10px] uppercase tracking-[0.14em] text-copper font-semibold">
          Proposed Change
        </div>
        {proposalStatus && (
          <span
            className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
              proposalStatus === 'applied'
                ? 'bg-success/15 text-success'
                : proposalStatus === 'rejected'
                ? 'bg-danger/15 text-danger'
                : 'bg-copper/15 text-copper'
            }`}
          >
            {proposalStatus}
          </span>
        )}
      </div>

      <div className="text-[13px] text-cream mt-1 font-medium">{title}</div>
      {description && (
        <p className="text-[11px] text-cream-dim mt-1 whitespace-pre-wrap">{description}</p>
      )}

      {validation && (
        <div className="mt-2 text-[10px] text-cream-faint">
          <div>
            Validation:{' '}
            <span className={validation.valid ? 'text-success' : 'text-danger'}>
              {validation.valid ? 'valid' : 'issues found'}
            </span>
          </div>
          {validation.issues?.length > 0 && (
            <div className="mt-1 text-danger">{validation.issues.join('; ')}</div>
          )}
          {validation.warnings?.length > 0 && (
            <div className="mt-1 text-warning">{validation.warnings.join('; ')}</div>
          )}
        </div>
      )}

      {specId && (
        <div className="mt-2 text-[10px] text-sage">
          Spec: {specTitle || specId}
        </div>
      )}

      <div className="mt-3 flex flex-wrap gap-2">
        {!proposalId && (
          <button
            className="px-2 py-1 rounded border border-copper/25 bg-copper/10 text-copper text-[11px] hover:bg-copper/15 disabled:opacity-50"
            onClick={() => void createProposalForMessage(message.id)}
            disabled={isChatStreaming}
          >
            Save Proposal
          </button>
        )}

        {proposalId && proposalStatus !== 'applied' && proposalStatus !== 'rejected' && (
          <>
            <button
              className="px-2 py-1 rounded border border-success/25 bg-success/10 text-success text-[11px] hover:bg-success/15 disabled:opacity-50"
              onClick={() => void applyProposalForMessage(message.id)}
              disabled={isChatStreaming}
            >
              Apply
            </button>
            <button
              className="px-2 py-1 rounded border border-danger/25 bg-danger/10 text-danger text-[11px] hover:bg-danger/15 disabled:opacity-50"
              onClick={() => void rejectProposalForMessage(message.id)}
              disabled={isChatStreaming}
            >
              Reject
            </button>
          </>
        )}

        {proposalId && (
          <button
            className="px-2 py-1 rounded border border-lavender/25 bg-lavender/10 text-lavender-bright text-[11px] hover:bg-lavender/15 disabled:opacity-50"
            onClick={() => void generateSpecForMessage(message.id)}
            disabled={isChatStreaming}
          >
            Generate Spec
          </button>
        )}
      </div>
    </div>
  )
}

export default function ChatPanel() {
  const {
    chatMessages,
    chatEnabled,
    chatDisabledReason,
    chatError,
    sendChatMessage,
    cancelChatResponse,
    isChatStreaming,
    clearChatError,
  } = useProjectStore()
  const [input, setInput] = useState('')
  const transcriptRef = useRef<HTMLDivElement>(null)

  const canSend = useMemo(
    () => chatEnabled && !isChatStreaming && input.trim().length > 0,
    [chatEnabled, isChatStreaming, input]
  )

  useEffect(() => {
    if (!transcriptRef.current) return
    transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight
  }, [chatMessages.length, isChatStreaming])

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const text = input.trim()
    if (!text) return

    setInput('')
    try {
      await sendChatMessage(text)
    } catch {
      setInput(text)
    }
  }

  return (
    <div className="h-full flex flex-col bg-surface border-t border-border">
      <div className="px-4 py-2 border-b border-border flex items-center justify-between">
        <div className="text-[10px] font-semibold text-cream-faint uppercase tracking-[0.15em]">
          Architecture Chat
        </div>
        {isChatStreaming && (
          <button
            onClick={cancelChatResponse}
            className="px-2 py-1 text-[10px] rounded bg-danger/10 border border-danger/20 text-danger hover:bg-danger/15"
          >
            Stop
          </button>
        )}
      </div>

      {!chatEnabled && (
        <div className="mx-4 mt-3 text-[11px] bg-copper/8 border border-copper/20 rounded-md p-2 text-copper">
          {chatDisabledReason || 'Chat is unavailable.'}
        </div>
      )}

      {chatError && (
        <button
          className="mx-4 mt-3 text-left text-[11px] bg-danger/10 border border-danger/20 rounded-md p-2 text-danger hover:bg-danger/15"
          onClick={clearChatError}
        >
          {chatError}
        </button>
      )}

      <div ref={transcriptRef} className="flex-1 overflow-y-auto px-4 py-3 space-y-3">
        {chatMessages.length === 0 ? (
          <div className="h-full flex items-center justify-center text-center">
            <div className="text-[12px] text-cream-faint">
              Ask the agent about architecture decisions, tradeoffs, and design changes.
            </div>
          </div>
        ) : (
          chatMessages.map((message) => (
            <MessageBubble key={message.id} message={message} />
          ))
        )}
      </div>

      <form onSubmit={onSubmit} className="p-3 border-t border-border bg-surface-light">
        <textarea
          value={input}
          onChange={(event) => setInput(event.target.value)}
          placeholder="Ask about architecture..."
          rows={2}
          className="w-full resize-none rounded-md bg-obsidian border border-border/60 px-3 py-2 text-[12px] text-cream placeholder:text-cream-faint focus:outline-none focus:border-copper/40"
          disabled={!chatEnabled || isChatStreaming}
        />
        <div className="mt-2 flex justify-end">
          <button
            type="submit"
            disabled={!canSend}
            className="px-3 py-1.5 rounded text-[11px] font-medium border border-copper/30 bg-copper/15 text-copper hover:bg-copper/25 disabled:opacity-40 disabled:cursor-not-allowed"
          >
            Send
          </button>
        </div>
      </form>
    </div>
  )
}

