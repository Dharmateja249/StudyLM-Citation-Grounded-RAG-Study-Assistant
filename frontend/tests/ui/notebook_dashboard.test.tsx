import React from 'react';
import { afterEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { NotebookDashboard } from '@/components/NotebookDashboard';
import { apiClient } from '@/lib/api/client';
import { useWorkspaceStore } from '@/stores/workspaceStore';

afterEach(() => { vi.restoreAllMocks(); });

it('retries a failed library request and filters without opening a deleting notebook', async () => {
  const base = { user_id: 'a', created_at: '2026-01-01T00:00:00Z' };
  vi.spyOn(apiClient, 'getNotebooks').mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce([
    { ...base, id: 'a', title: 'Database Systems', status: 'active' },
    { ...base, id: 'b', title: 'Archive', status: 'deleting' },
  ]);
  const open = vi.fn();
  render(<NotebookDashboard onOpen={open} onHome={vi.fn()} />);
  fireEvent.click(await screen.findByText('Try again'));
  expect(await screen.findByRole('button', {name: /Archive/})).toBeDisabled();
  fireEvent.change(screen.getByRole('searchbox'), {target: {value: ' dataBASE '}});
  expect(screen.queryByText('Archive')).not.toBeInTheDocument();
  fireEvent.click(screen.getByText('Database Systems'));
  expect(open).toHaveBeenCalledWith('a');
});

it('discards source filters and the persisted source when switching notebooks', () => {
  const state = useWorkspaceStore.getState();
  state.setActiveNotebookId('first');
  state.setActiveSourceId('old');
  state.selectAllSources(['old']);
  state.setTotalSourceCount(1);
  state.setActiveNotebookId('second');
  expect(useWorkspaceStore.getState()).toMatchObject({
    activeSourceId: null, activeCitations: [], selectedSourceIds: [], totalSourceCount: 0,
  });
  expect(localStorage.getItem('studylm_active_source_id')).toBeNull();
});
