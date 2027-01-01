import React from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { StudyTools } from '@/components/chat/StudyTools';
import { apiClient } from '@/lib/api/client';

vi.mock('@/lib/api/client', () => ({ apiClient: { study: vi.fn(), review: vi.fn() } }));
const item = {question: 'Which property?', choices: ['Atomicity', 'Isolation', 'Consistency', 'Durability'],
  answer: 'Atomicity', explanation: 'All or nothing', references: [{title:'Lecture', page:1, seconds:null, quote:'All writes'}]};
const click = (text: string) => fireEvent.click(screen.getByText(text));
function open(ids = ['a']) {
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  render(<StudyTools id="book" ids={ids} />);
  fireEvent.click(screen.getByRole('button', {name:'Study tools'}));
}
afterEach(() => { vi.useRealTimers(); vi.clearAllMocks(); });

it('reveals the answer and source only after a choice', async () => {
  vi.mocked(apiClient.study).mockResolvedValueOnce([item]);
  open();
  expect(screen.getByText('Compare')).toBeDisabled();
  click('Quiz');
  await screen.findByText(item.question);
  expect(screen.queryByText(item.explanation)).toBeNull();
  click('Isolation');
  expect(screen.getByText(/Correct answer — Atomicity/)).toBeTruthy();
  expect(screen.getByText('All writes')).toBeTruthy();
  click('Finish');
  expect(screen.getByText('Quiz')).toBeTruthy();
});

it('reschedules missed cards after a minute', async () => {
  vi.mocked(apiClient.study).mockResolvedValueOnce([{...item, choices:[]}]);
  open();
  click('Flashcards');
  await screen.findByText(item.question);
  vi.useFakeTimers();
  click('Reveal answer');
  vi.mocked(apiClient.review).mockResolvedValueOnce([{...item, choices:[], due: Date.now()+60000, reviews:1}]);
  await act(async () => click('Again · 1 min'));
  expect(apiClient.review).toHaveBeenCalledWith('book', ['a'], expect.anything(), false);
  expect(screen.queryByText(item.question)).toBeNull();
  act(() => vi.advanceTimersByTime(60001));
  expect(screen.getByText('Reveal answer')).toBeTruthy();
});

it('keeps comparison scoped on failure', async () => {
  vi.mocked(apiClient.study).mockRejectedValueOnce(new Error('Try again'));
  open(['a','b']);
  click('Compare');
  await screen.findByText('Try again');
  expect(apiClient.study).toHaveBeenCalledWith('book','compare',['a','b']);
});

it('resumes a saved deck without showing future answers', async () => {
  vi.mocked(apiClient.study).mockResolvedValueOnce([
    {...item, choices: [], due: Date.now() + 86400000, reviews: 3, interval: 86400000},
  ]);
  open();
  click('Flashcards');
  await screen.findByText(/3 reviews saved/);
  expect(screen.getByText(/Reviews complete/)).toBeTruthy();
  expect(screen.queryByText(item.answer)).toBeNull();
});

it('keeps a revealed card available after a failed save', async () => {
  vi.mocked(apiClient.study).mockResolvedValueOnce([{...item, choices:[], reviews:0}]);
  vi.mocked(apiClient.review).mockRejectedValueOnce(new Error('Save failed'));
  open();
  click('Flashcards');
  await screen.findByText(item.question);
  click('Reveal answer');
  click('Remembered · 5 min');
  await screen.findByText('Save failed');
  expect(screen.getByText(item.answer)).toBeTruthy();
  expect(screen.getByText(/0 reviews saved/)).toBeTruthy();
});

it('tracks quiz progress, marks both outcomes and clears the previous score on restart', async () => {
  vi.mocked(apiClient.study).mockResolvedValueOnce([item, {...item, question:'Second question'}]).mockResolvedValueOnce([item]);
  open();
  click('Quiz');
  await screen.findByText('Question 1 of 2');
  click('Isolation');
  expect(screen.getByText('Isolation')).toHaveAttribute('data-state', 'wrong');
  expect(screen.getByText('Atomicity')).toHaveAttribute('data-state', 'correct');
  click('Next');
  expect(screen.getByText('Question 2 of 2')).toBeTruthy();
  click('Atomicity');
  click('Finish');
  expect(screen.getByText('Quiz complete · 1 of 2 correct')).toBeTruthy();
  click('Quiz');
  await screen.findByText('Question 1 of 1');
  expect(screen.queryByText(/Quiz complete/)).toBeNull();
});
