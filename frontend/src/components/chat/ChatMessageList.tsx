'use client';

/**
 * Conversational Message List & Grounded Thread
 * File: frontend/src/components/chat/ChatMessageList.tsx
 *
 * Implements:
 * - User and assistant chat bubbles
 * - Calibrated refusal warning alert ("I don't have enough information in your notes to answer that.")
 * - Grounded markdown with interactive citation pills
 * - Real-time streaming bubble with typing indicator
 * - Scroll to the newly submitted prompt once so streaming answers start in view without jumping to the bottom
 */

import { scrollBehavior } from '@/lib/scrollBehavior';
import React, { useEffect, useRef } from 'react';
import { ChatMessageRead, ResolvedCitation } from '@/types/api';
import { useWorkspaceStore } from '@/stores/workspaceStore';
import { BrandMark } from '../BrandMark';
import { GroundedMarkdown } from './GroundedMarkdown';
import { User, AlertCircle, Loader2, Sparkles } from 'lucide-react';

const STARTER_CHIPS = [
  {
    id: 'summarize',
    text: 'Summarize this material',
    testId: 'starter-chip-summarize',
    aliasTestId: 'starter-prompt-chip-summarize-this-material',
  },
  {
    id: 'compare',
    text: 'Compare viewpoints',
    testId: 'starter-chip-compare',
    aliasTestId: 'starter-prompt-chip-compare-viewpoints',
  },
  {
    id: 'questions',
    text: 'Generate practice questions',
    testId: 'starter-chip-questions',
    aliasTestId: 'starter-prompt-chip-generate-practice-questions',
  },
  {
    id: 'analogies',
    text: 'Explain with simple analogies',
    testId: 'starter-chip-analogies',
    aliasTestId: 'starter-prompt-chip-explain-with-simple-analogies',
  },
];

export interface ChatMessageListProps {
  messages: ChatMessageRead[];
  isStreaming?: boolean;
  streamingText?: string;
  streamingCitations?: ResolvedCitation[];
  refusalMessage?: string | null;
  onSelectPrompt?: (prompt: string) => void;
  className?: string;
}

export function ChatMessageList({
  messages,
  isStreaming = false,
  streamingText = '',
  streamingCitations = [],
  refusalMessage = null,
  onSelectPrompt,
  className = '',
}: ChatMessageListProps) {
  const lastUserMsgRef = useRef<HTMLDivElement>(null);
  const lastScrolledUserIdRef = useRef<string | null>(null);

  useEffect(() => {
    const lastMsg = messages[messages.length - 1];
    if (lastMsg?.role === 'user' && lastMsg.id !== lastScrolledUserIdRef.current) {
      lastScrolledUserIdRef.current = lastMsg.id;
      if (lastUserMsgRef.current && typeof lastUserMsgRef.current.scrollIntoView === 'function') {
        lastUserMsgRef.current.scrollIntoView({ behavior: scrollBehavior(), block: 'start' });
      }
    }
  }, [messages]);

  return (
    <div
      data-testid="chat-message-list"
      className={`flex-1 overflow-y-auto px-4 sm:px-7 py-6 space-y-7 ${className}`}
    >
      {messages.length === 0 && !isStreaming && (
        <div className="flex flex-col items-center justify-center min-h-full text-center p-3 text-muted-foreground">
          <div className="mb-4"><BrandMark size={48} /></div>
          <h3 className="font-semibold text-foreground text-2xl tracking-tight mb-2">
            What are you studying?
          </h3>
          <p className="text-sm leading-relaxed max-w-sm mb-6">
            Add a PDF or YouTube lecture to your notebook. Ask a question, then open a citation to check the original passage.
          </p>

          {/* Clickable Starter Prompt Chips */}
          <div
            className="flex flex-wrap gap-2 justify-center max-w-md"
            data-testid="starter-prompt-chips"
          >
            {STARTER_CHIPS.map((chip) => (
              <button
                key={chip.id}
                type="button"
                onClick={() => onSelectPrompt?.(chip.text)}
                data-testid={chip.testId}
                data-testid-alias={chip.aliasTestId}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border border-border bg-card hover:bg-primary/10 hover:border-primary/40 text-xs font-medium text-foreground transition-all cursor-pointer shadow-sm hover:shadow"
              >
                <Sparkles className="w-3.5 h-3.5 text-[#8B83FF]" />
                <span>{chip.text}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Render Message History */}
      {messages.map((msg, idx) => {
        const isUser = msg.role === 'user';
        const isLatestUser = isUser && idx === messages.length - 1;
        return (
          <div
            key={msg.id}
            ref={isLatestUser ? lastUserMsgRef : undefined}
            data-testid={isUser ? 'user-message-bubble' : 'assistant-message-bubble'}
            className={`flex gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}
          >
            {!isUser && (
              <div className="w-7 h-7 rounded-full bg-primary/10 flex items-center justify-center flex-shrink-0 text-primary">
                <BrandMark size={19} />
              </div>
            )}

            <div
              onMouseEnter={() => {
                if (!isUser && msg.citations && msg.citations.length > 0) {
                  useWorkspaceStore.getState().setActiveCitations(msg.citations);
                }
              }}
              onClick={() => {
                if (!isUser && msg.citations && msg.citations.length > 0) {
                  useWorkspaceStore.getState().setActiveCitations(msg.citations);
                }
              }}
              className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm ${
                isUser
                  ? 'bg-[#343152] text-foreground rounded-tr-sm'
                  : 'min-w-0 !px-0 !py-0 leading-7 text-foreground break-words cursor-pointer'
              }`}
            >
              {isUser ? (
                <p className="whitespace-pre-wrap">{msg.content}</p>
              ) : (
                <><div className="font-semibold text-primary mb-2">StudyLM</div><GroundedMarkdown content={msg.content} citations={msg.citations} /></>
              )}
            </div>

            {isUser && (
              <div className="w-7 h-7 rounded-full bg-muted flex items-center justify-center flex-shrink-0 text-muted-foreground">
                <User className="w-4 h-4" />
              </div>
            )}
          </div>
        );
      })}

      {/* Real-Time Streaming Assistant Bubble */}
      {isStreaming && (
        <div
          data-testid="streaming-assistant-bubble"
          className="flex gap-3 justify-start"
        >
          <div className="w-7 h-7 rounded-full bg-primary/10 flex items-center justify-center flex-shrink-0 text-primary animate-pulse">
            <BrandMark size={19} />
          </div>

          <div className="max-w-[85%] rounded-2xl px-4 py-2.5 text-sm bg-muted/60 text-foreground border border-border/50 rounded-tl-sm">
            {streamingText ? (
              <GroundedMarkdown content={streamingText} citations={streamingCitations} />
            ) : (
              <div className="flex items-center gap-2 text-xs text-muted-foreground">
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                <span>Consulting notes & sources...</span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Calibrated Retrieval Refusal Banner */}
      {refusalMessage && (
        <div
          data-testid="calibrated-refusal-notice"
          className="flex items-center gap-2 p-3 rounded-lg border border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400 text-xs font-medium"
        >
          <AlertCircle className="w-4 h-4 flex-shrink-0 text-amber-500" />
          <span>{refusalMessage}</span>
        </div>
      )}
    </div>
  );
}
