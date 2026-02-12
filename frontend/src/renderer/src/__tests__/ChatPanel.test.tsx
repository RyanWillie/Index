import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import ChatPanel from '../components/ChatPanel'
import { useProjectStore } from '../stores/projectStore'

describe('ChatPanel', () => {
  beforeEach(() => {
    useProjectStore.setState({
      chatMessages: [],
      chatEnabled: false,
      chatDisabledReason: 'Chat is available after indexing completes.',
      isChatStreaming: false,
      activeChatRequestId: null,
      activeAssistantMessageId: null,
      chatError: null,
      sendChatMessage: vi.fn(async () => {}),
      cancelChatResponse: vi.fn(),
      clearChatError: vi.fn(),
      createProposalForMessage: vi.fn(async () => {}),
      applyProposalForMessage: vi.fn(async () => {}),
      rejectProposalForMessage: vi.fn(async () => {}),
      generateSpecForMessage: vi.fn(async () => {}),
    } as any)
  })

  it('shows disabled reason when chat is unavailable', () => {
    render(<ChatPanel />)
    expect(
      screen.getByText('Chat is available after indexing completes.')
    ).toBeInTheDocument()
  })

  it('calls cancel action when stop is clicked', () => {
    const cancel = vi.fn()
    useProjectStore.setState({
      chatEnabled: true,
      isChatStreaming: true,
      cancelChatResponse: cancel,
    } as any)

    render(<ChatPanel />)
    fireEvent.click(screen.getByRole('button', { name: 'Stop' }))
    expect(cancel).toHaveBeenCalledTimes(1)
  })

  it('renders proposal actions and triggers handlers', () => {
    const applyProposalForMessage = vi.fn(async () => {})
    const rejectProposalForMessage = vi.fn(async () => {})
    const generateSpecForMessage = vi.fn(async () => {})

    useProjectStore.setState({
      chatEnabled: true,
      chatDisabledReason: null,
      chatMessages: [
        {
          id: 'assistant-1',
          project_id: 'project-1',
          role: 'assistant',
          content: 'Here is a proposal.',
          metadata: {
            proposal: {
              feature_name: 'Add cache',
              description: 'Introduce a read-through cache.',
            },
            proposal_id: 'proposal-1',
            proposal_status: 'pending',
          },
        },
      ],
      applyProposalForMessage,
      rejectProposalForMessage,
      generateSpecForMessage,
    } as any)

    render(<ChatPanel />)

    fireEvent.click(screen.getByRole('button', { name: 'Apply' }))
    fireEvent.click(screen.getByRole('button', { name: 'Reject' }))
    fireEvent.click(screen.getByRole('button', { name: 'Generate Spec' }))

    expect(applyProposalForMessage).toHaveBeenCalledWith('assistant-1')
    expect(rejectProposalForMessage).toHaveBeenCalledWith('assistant-1')
    expect(generateSpecForMessage).toHaveBeenCalledWith('assistant-1')
  })
})

