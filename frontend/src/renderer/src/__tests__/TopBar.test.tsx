import { render, screen } from '@testing-library/react'
import { describe, it, expect, beforeEach, vi } from 'vitest'
import TopBar from '../components/TopBar'
import { useProjectStore } from '../stores/projectStore'

describe('TopBar', () => {
  beforeEach(() => {
    useProjectStore.setState({
      currentProject: null,
      graphData: null,
      systemMetadata: null,
      selectedComponent: null,
      indexingProgress: 0,
      indexingPhase: '',
      indexingMessage: '',
      isIndexing: false,
    })
  })

  it('shows project name and status when project is loaded', () => {
    useProjectStore.setState({
      currentProject: {
        id: 'p1',
        name: 'Test Project',
        path: '/tmp/project',
        status: 'indexed',
      },
    })

    render(
      <TopBar
        onToggleSidePanel={vi.fn()}
        onToggleDetailPanel={vi.fn()}
        onOpenSettings={vi.fn()}
      />
    )

    expect(screen.getByText('Project')).toBeInTheDocument()
    expect(screen.getByText('Test Project')).toBeInTheDocument()
    expect(screen.getByText('indexed')).toBeInTheDocument()
  })

  it('disables the index button and shows progress while indexing', () => {
    useProjectStore.setState({
      isIndexing: true,
      indexingProgress: 42,
      indexingMessage: 'Indexing files...',
    })

    render(
      <TopBar
        onToggleSidePanel={vi.fn()}
        onToggleDetailPanel={vi.fn()}
        onOpenSettings={vi.fn()}
      />
    )

    expect(screen.getByText('Indexing files...')).toBeInTheDocument()
    const button = screen.getByRole('button', { name: /indexing/i })
    expect(button).toBeDisabled()
  })
})
