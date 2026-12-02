'use client';

/**
 * Grounded Markdown Renderer
 * File: frontend/src/components/chat/GroundedMarkdown.tsx
 *
 * Implements:
 * - Clean ChatGPT/Gemini-style rendering for headings, bullet/numbered lists, bold, code, and paragraphs
 * - Replacement of [[cite:N]] and [N] markers with inline <CitationChip /> pills
 * - Rendering of [Citation Unverified] warning badges without throwing or crashing
 * - Safe AST tokenization preventing XSS
 */

import React, { useMemo } from 'react';
import { ResolvedCitation } from '@/types/api';
import { CitationChip } from './CitationChip';
import { AlertTriangle } from 'lucide-react';

export interface GroundedMarkdownProps {
  content: string;
  citations?: ResolvedCitation[] | Record<number, ResolvedCitation>;
  className?: string;
}

function renderInlineTokens(
  text: string,
  citationMap: Map<number, ResolvedCitation>,
  keyPrefix: string
): React.ReactNode[] {
  const regex = /(\[\[cite:\d+\]\]|\[Citation Unverified\]|\[\[cite:unverified\]\]|\[\d+\]|\*\*[^*\n]+?\*\*|\*[^*\n]+?\*|`[^`\n]+?`)/g;
  const parts = text.split(regex);

  return parts.map((part, index) => {
    if (!part) return null;

    const citeMatch = part.match(/^\[\[cite:(\d+)\]\]$/);
    if (citeMatch) {
      const markerId = parseInt(citeMatch[1], 10);
      const resolvedCitation = citationMap.get(markerId);
      return (
        <CitationChip
          key={`${keyPrefix}-cite-${markerId}-${index}`}
          markerId={markerId}
          citation={resolvedCitation}
        />
      );
    }

    const singleCiteMatch = part.match(/^\[(\d+)\]$/);
    if (singleCiteMatch) {
      const markerId = parseInt(singleCiteMatch[1], 10);
      const resolvedCitation = citationMap.get(markerId);
      if (resolvedCitation) {
        return (
          <CitationChip
            key={`${keyPrefix}-single-${markerId}-${index}`}
            markerId={markerId}
            citation={resolvedCitation}
          />
        );
      }
      return <span key={`${keyPrefix}-bracket-${markerId}-${index}`}>[{markerId}]</span>;
    }

    if (part === '[Citation Unverified]' || part === '[[cite:unverified]]') {
      return (
        <span
          key={`${keyPrefix}-unverified-${index}`}
          data-testid="unverified-citation-badge"
          className="inline-flex items-center gap-1 px-1.5 py-0.5 mx-1 text-xs font-medium rounded border border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400 cursor-help"
          title="Citation not found in source notes"
          aria-label="Citation Unverified: Citation not found in source notes"
        >
          <AlertTriangle className="w-3 h-3 text-amber-500 inline" />
          <span>[Citation Unverified]</span>
        </span>
      );
    }

    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={`${keyPrefix}-bold-${index}`} className="font-semibold text-foreground">
          {renderInlineTokens(part.slice(2, -2), citationMap, `${keyPrefix}-b-${index}`)}
        </strong>
      );
    }

    if (part.startsWith('*') && part.endsWith('*') && !part.startsWith('**') && part.length > 2) {
      return (
        <em key={`${keyPrefix}-em-${index}`} className="italic text-foreground">
          {renderInlineTokens(part.slice(1, -1), citationMap, `${keyPrefix}-em-${index}`)}
        </em>
      );
    }

    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={`${keyPrefix}-code-${index}`}
          className="px-1.5 py-0.5 rounded bg-muted font-mono text-xs text-foreground"
        >
          {part.slice(1, -1)}
        </code>
      );
    }

    return <React.Fragment key={`${keyPrefix}-txt-${index}`}>{part}</React.Fragment>;
  });
}

export function GroundedMarkdown({
  content,
  citations,
  className = '',
}: GroundedMarkdownProps) {
  const citationMap = useMemo(() => {
    const map = new Map<number, ResolvedCitation>();
    let list: any[] = [];
    if (typeof citations === 'string') {
      try {
        const parsed = JSON.parse(citations);
        if (Array.isArray(parsed)) list = parsed;
      } catch {}
    } else if (Array.isArray(citations)) {
      list = citations;
    } else if (citations && typeof citations === 'object') {
      list = Object.values(citations);
    }

    for (const c of list) {
      if (!c) continue;
      const markerId = Number(c.marker_id ?? c.markerId ?? c.id);
      if (!isNaN(markerId)) {
        map.set(markerId, c as ResolvedCitation);
      }
    }
    return map;
  }, [citations]);

  const renderedBlocks = useMemo(() => {
    if (!content) return null;

    // Split fenced code blocks first so ASCII diagrams/code stay formatted cleanly
    const codeFenceSplit = content.split(/(```[\s\S]*?```)/g);
    const elements: React.ReactNode[] = [];

    codeFenceSplit.forEach((segment, segIdx) => {
      if (!segment) return;

      if (segment.startsWith('```') && segment.endsWith('```') && segment.length >= 6) {
        const inner = segment.slice(3, -3).replace(/^[a-zA-Z0-9_-]*\n/, '');
        elements.push(
          <pre
            key={`pre-${segIdx}`}
            className="my-3 p-3 rounded-lg bg-muted/80 border border-border/60 overflow-x-auto text-xs font-mono text-foreground leading-snug"
          >
            <code>{inner}</code>
          </pre>
        );
        return;
      }

      const lines = segment.split(/\r?\n/);
      let i = 0;

      while (i < lines.length) {
        const line = lines[i];
        const trimmed = line.trim();

        if (!trimmed) {
          i++;
          continue;
        }

        // Horizontal rule
        if (/^[-*_]{3,}$/.test(trimmed)) {
          elements.push(<hr key={`hr-${segIdx}-${i}`} className="my-3 border-border/60" />);
          i++;
          continue;
        }

        // Headings (#, ##, ###, ####)
        const headingMatch = trimmed.match(/^(#{1,4})\s+(.*)$/);
        if (headingMatch) {
          const level = headingMatch[1].length;
          const headingText = headingMatch[2];
          const sizeClass =
            level <= 2
              ? 'text-base font-bold mt-4 mb-2'
              : level === 3
              ? 'text-sm font-bold mt-3.5 mb-1.5'
              : 'text-sm font-semibold mt-3 mb-1';
          elements.push(
            <h3 key={`h-${segIdx}-${i}`} className={`${sizeClass} text-foreground tracking-tight`}>
              {renderInlineTokens(headingText, citationMap, `h-${segIdx}-${i}`)}
            </h3>
          );
          i++;
          continue;
        }

        // Unordered bullet list group (* or -)
        if (/^[*-]\s+/.test(trimmed)) {
          const items: React.ReactNode[] = [];
          const startIdx = i;
          while (i < lines.length && /^[*-]\s+/.test(lines[i].trim())) {
            const itemText = lines[i].trim().replace(/^[*-]\s+/, '');
            items.push(
              <li key={`ul-li-${segIdx}-${i}`} className="leading-relaxed">
                {renderInlineTokens(itemText, citationMap, `ul-${segIdx}-${i}`)}
              </li>
            );
            i++;
          }
          elements.push(
            <ul key={`ul-${segIdx}-${startIdx}`} className="list-disc pl-5 my-2 space-y-1.5 text-foreground">
              {items}
            </ul>
          );
          continue;
        }

        // Ordered list group (1. 2. ...)
        if (/^\d+\.\s+/.test(trimmed)) {
          const items: React.ReactNode[] = [];
          const startIdx = i;
          while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
            const itemText = lines[i].trim().replace(/^\d+\.\s+/, '');
            items.push(
              <li key={`ol-li-${segIdx}-${i}`} className="leading-relaxed">
                {renderInlineTokens(itemText, citationMap, `ol-${segIdx}-${i}`)}
              </li>
            );
            i++;
          }
          elements.push(
            <ol key={`ol-${segIdx}-${startIdx}`} className="list-decimal pl-5 my-2 space-y-1.5 text-foreground">
              {items}
            </ol>
          );
          continue;
        }

        // Regular paragraph (group consecutive plain text lines until blank line or block element)
        const paraLines: string[] = [];
        const paraStart = i;
        while (
          i < lines.length &&
          lines[i].trim() !== '' &&
          !/^(#{1,4})\s+/.test(lines[i].trim()) &&
          !/^[*-]\s+/.test(lines[i].trim()) &&
          !/^\d+\.\s+/.test(lines[i].trim()) &&
          !/^[-*_]{3,}$/.test(lines[i].trim())
        ) {
          paraLines.push(lines[i].trim());
          i++;
        }

        elements.push(
          <p key={`p-${segIdx}-${paraStart}`} className="my-2 leading-relaxed text-foreground">
            {renderInlineTokens(paraLines.join(' '), citationMap, `p-${segIdx}-${paraStart}`)}
          </p>
        );
      }
    });

    return elements;
  }, [content, citationMap]);

  return (
    <div
      data-testid="grounded-markdown"
      className={`max-w-none text-sm text-foreground leading-relaxed space-y-1 ${className}`}
    >
      {renderedBlocks}
    </div>
  );
}
