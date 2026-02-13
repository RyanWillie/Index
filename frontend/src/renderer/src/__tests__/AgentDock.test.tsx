import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AgentDock from '../components/AgentDock'
import { useProjectStore } from '../stores/projectStore'

describe('AgentDock', () => {
  beforeEach(() => {
    useProjectStore.setState({
      chatMessages: [],
      chatEnabled: false,
      chatDisabledReason: 'Chat unavailable',
      isChatStreaming: false,
      chatError: null,
      agentActivityLog: [],
      isIndexing: false,
      showActivityLog: false,
      sendChatMessage: vi.fn(async () => {}),
      cancelChatResponse: vi.fn(),
      clearChatError: vi.fn(),
      createProposalForMessage: vi.fn(async () => {}),
      applyProposalForMessage: vi.fn(async () => {}),
      rejectProposalForMessage: vi.fn(async () => {}),
      generateSpecForMessage: vi.fn(async () => {}),
      toggleActivityLog: vi.fn(),
    } as any)
  })

  it('defaults to chat tab and switches to activity tab', () => {
    render(<AgentDock />)

    expect(screen.getByText('Architecture Chat')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /activity/i }))

    expect(screen.getByText('Agent Activity')).toBeInTheDocument()
  })

  it('switches to terminal tab', () => {
    render(<AgentDock />)

    fireEvent.click(screen.getByRole('button', { name: /terminal/i }))

    expect(screen.getByText('Terminal Session')).toBeInTheDocument()
  })
})
