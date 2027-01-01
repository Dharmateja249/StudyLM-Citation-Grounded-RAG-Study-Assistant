'use client';

import { useEffect, useState } from 'react';
import { ArrowRight, BookOpen, LogOut, Plus, Search } from 'lucide-react';
import { apiClient } from '@/lib/api/client';
import { useAuthStore } from '@/stores/authStore';
import type { NotebookRead } from '@/types/api';
import { BrandMark } from './BrandMark';
import { NotebookModal } from './sidebar/NotebookModal';

interface Props {
  onOpen: (id: string) => void;
  onHome: () => void;
}

export function NotebookDashboard({ onOpen, onHome }: Props) {
  const { user, logout } = useAuthStore();
  const [books, setBooks] = useState<NotebookRead[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [creating, setCreating] = useState(false);
  const [term, setTerm] = useState('');

  useEffect(() => {
    let active = true;
    setFailed(false);
    apiClient.getNotebooks().then(
      data => { if (active) setBooks(data); },
      () => { if (active) setFailed(true); }
    );
    return () => { active = false; };
  }, [attempt]);

  const matches = books?.filter(book =>
    book.title.toLowerCase().includes(term.trim().toLowerCase())
  );
  return (
    <div className="library" data-testid="notebook-dashboard">
      <header>
        <div className="library-row">
          <button onClick={onHome} aria-label="StudyLM home" className="flex items-center gap-2 text-xl font-bold tracking-tight">
            <BrandMark /> StudyLM
          </button>
          <span className="hidden sm:block ml-auto truncate text-sm text-muted-foreground">{user?.email}</span>
          <button className="flex items-center gap-2 text-sm shrink-0" onClick={() => { logout(); onHome(); }}>
            <LogOut size={16} /> Sign out
          </button>
        </div>
      </header>
      <main>
        <div className="library-row flex-wrap">
          <div>
            <h1>My notebooks</h1>
            <p>Keep your sources, questions and citations together.</p>
          </div>
          <button data-testid="new-notebook-trigger-btn" className="library-create" onClick={() => setCreating(true)}>
            <Plus size={18} /> New notebook
          </button>
        </div>
        {failed ? (
          <div role="alert" className="library-state">
            Couldn’t load your notebooks.
            <button className="text-primary underline" onClick={() => setAttempt(n => n + 1)}>Try again</button>
          </div>
        ) : !books ? (
          <div className="library-state" role="status">Loading notebooks…</div>
        ) : !books.length ? (
          <div className="library-state">
            <BrandMark size={54} />
            <h2>Start with a subject</h2>
            <p>Create a notebook, then add a PDF or a YouTube lecture to ask your first question.</p>
            <button className="text-primary font-semibold" onClick={() => setCreating(true)}>Create your first notebook →</button>
          </div>
        ) : (
          <>
            <label className="library-search">
              <Search size={18} />
              <input aria-label="Search notebooks" type="search" placeholder="Search notebooks" value={term} onChange={e => setTerm(e.target.value)} />
            </label>
            <p role="status" className={matches?.length ? 'sr-only' : undefined}>
              {matches?.length
                ? `${matches.length} ${matches.length === 1 ? 'notebook' : 'notebooks'} found`
                : 'No notebooks match your search.'}
            </p>
            <div className="library-grid">
              {matches?.map(book => (
                <button key={book.id} className="book-tile" disabled={book.status !== 'active'} onClick={() => onOpen(book.id)}>
                  <span className="book-cover"><BookOpen size={28} /></span>
                  <strong>{book.title}</strong>
                  <span className="flex items-center justify-between text-sm text-muted-foreground">
                    {book.status === 'active' ? (
                      <>Created {new Date(book.created_at).toLocaleDateString(undefined, {dateStyle: 'medium'})}<ArrowRight size={18} /></>
                    ) : book.status === 'deleting' ? 'Deleting…' : 'Unavailable'}
                  </span>
                </button>
              ))}
            </div>
          </>
        )}
      </main>
      {creating && <NotebookModal isOpen onCreated={book => onOpen(book.id)} onClose={() => setCreating(false)} />}
    </div>
  );
}
