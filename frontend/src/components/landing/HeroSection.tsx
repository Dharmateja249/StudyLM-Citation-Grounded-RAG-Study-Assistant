'use client';

import React, { useState } from 'react';
import { ArrowRight, BookOpen, FileText, ChevronLeft, ChevronRight, Video, ArrowDown } from 'lucide-react';

import { BrandMark } from '../BrandMark';

export interface HeroSectionProps {
  onGetStarted?: () => void;
  onExploreDemo?: () => void;
  defaultCitation?: 1 | 2 | 3;
}

interface CitationItem {
  id: 1 | 2 | 3;
  sourceTitle: string;
  subhead: string;
  section: string;
  contextBefore: string;
  activeQuote: string;
  contextAfter: string;
  label: string;
  counter: string;
  badge: string;
  type: 'pdf' | 'video';
}

const CITATION_DATA: Record<1 | 2 | 3, CitationItem> = {
  1: {
    id: 1,
    sourceTitle: 'Memory & Learning.pdf',
    subhead: 'Chapter 3 · Retrieval practice · Page 12 of 24',
    section: '3.2 RETRIEVAL AS A LEARNING EVENT',
    contextBefore:
      'Repeated study can increase familiarity with a text. That feeling, however, does not necessarily indicate that the information can be recalled later.',
    activeQuote:
      '“Actively retrieving information from memory improves retention on a later test more than repeated study.”',
    contextAfter:
      'The important distinction is between recognizing an explanation and producing it without the source in view.',
    label: 'PASSAGE REFERENCED BY CITATION 1',
    counter: 'Evidence 1 of 3',
    badge: '12 / 24',
    type: 'pdf',
  },
  2: {
    id: 2,
    sourceTitle: 'Cognitive Psychology.pdf',
    subhead: 'Chapter 6 · Familiarity vs Recall · Page 48 of 120',
    section: '6.1 RECOGNITION VERSUS PRODUCTION',
    contextBefore:
      'Students often conflate fluent reading with actual mastery of underlying mechanisms. Recognition memory relies on familiarity signals, whereas recall requires direct retrieval pathways.',
    activeQuote:
      '“Familiarity with a text is different from being able to recall it.”',
    contextAfter:
      'Testing forces direct retrieval paths, differentiating passive familiarity from durable comprehension.',
    label: 'PASSAGE REFERENCED BY CITATION 2',
    counter: 'Evidence 2 of 3',
    badge: '48 / 120',
    type: 'pdf',
  },
  3: {
    id: 3,
    sourceTitle: 'Retrieval practice',
    subhead: 'YouTube lecture · 18:42',
    section: 'LECTURE TIMESTAMP 18:42 — FEEDBACK LOOPS',
    contextBefore:
      'Without immediate targeted feedback, retrieval attempts risk reinforcing misconceptions. During active testing, immediate feedback identifies misconception boundaries.',
    activeQuote:
      '“Feedback then helps you correct what you missed before the next attempt. Use feedback to correct gaps after an attempt to recall.”',
    contextAfter:
      'Re-evaluating the source material immediately after recall locks in verified corrections.',
    label: 'PASSAGE REFERENCED BY CITATION 3',
    counter: 'Evidence 3 of 3',
    badge: '18:42',
    type: 'video',
  },
};

export function HeroSection({
  onGetStarted,
  onExploreDemo,
  defaultCitation = 1,
}: HeroSectionProps) {
  const [activeCitation, setActiveCitation] = useState<1 | 2 | 3>(defaultCitation);

  const currentCitation = CITATION_DATA[activeCitation] || CITATION_DATA[1];

  const citation = (id: 1 | 2 | 3) => (
    <button
      data-testid={`hero-citation-${id}`}
      className={`sample-ref ${activeCitation === id ? 'bg-[#8B83FF] scale-105' : ''}`}
      aria-label={`View Citation ${id}`}
      aria-pressed={activeCitation === id}
      onClick={() => {
        setActiveCitation(id);
        if (window.matchMedia?.('(max-width: 720px)').matches) {
          document.getElementById('sample-evidence')?.scrollIntoView({ block: 'nearest' });
        }
      }}
    >[{id}]</button>
  );

  const item = currentCitation;
  return (
    <section id="hero" className="study-hero" aria-label="Hero Section" data-testid="landing-hero-section">
      <div className="hero-intro">
        <div className="hero-label">AI study workspace</div>
        <h1>Ask your notes.<br /><span>Check the source.</span></h1>
        <p>Ask questions across your PDFs and YouTube lectures. Follow each citation to the page or timestamp behind the answer.</p>
        <div className="hero-actions">
          <button className="hero-start" data-testid="hero-get-started-btn" onClick={onGetStarted}>
            Start studying <ArrowRight size={17} />
          </button>
          <a href="#how-it-works" className="demo-link">
            How it works <ArrowDown size={16}/>
          </a>
        </div>
      </div>
      <div className="sample-frame" id="example">
        <div className="sample-top">
          <div><BookOpen size={17}/> Learning &amp; memory</div>
          <span>Interactive demo</span>
          <button data-testid="hero-explore-demo-btn" onClick={onExploreDemo}>Open workspace <ArrowRight size={14}/></button>
        </div>
        <div className="sample-grid">
          <div className="sample-chat">
            <div className="sample-question">Why does retrieval practice improve memory?</div>
            <div className="answer-name"><BrandMark size={22}/>StudyLM</div>
            <p>Practice makes it easier to recall an idea later. {citation(1)} Rereading can feel familiar without improving recall. {citation(2)} Feedback helps you spot gaps. {citation(3)}</p>
          </div>
          <div className="sample-inspector" id="sample-evidence">
            <div className="evidence-tools">
              <span>Sources</span>
              {([1, 2, 3] as const).map(id => (
                <button key={id} data-testid={`hero-citation-pill-${id}`}
                  className={activeCitation === id ? 'bg-[#8B83FF] scale-105' : ''}
                  aria-label={`Source ${id}`} aria-pressed={activeCitation === id}
                  onClick={() => setActiveCitation(id)}>{id}</button>
              ))}
              <small>{item.counter}</small>
              <button aria-label="Previous Citation" onClick={() => setActiveCitation(activeCitation === 1 ? 3 : activeCitation === 2 ? 1 : 2)}><ChevronLeft size={16}/></button>
              <button aria-label="Next Citation" onClick={() => setActiveCitation(activeCitation === 3 ? 1 : activeCitation === 2 ? 3 : 2)}><ChevronRight size={16}/></button>
            </div>
            <article className="source-sheet" data-testid="hero-excerpt-highlight" aria-live="polite">
              <div className="source-heading">
                {item.type === 'pdf' ? <FileText size={18}/> : <Video size={18}/>}
                <strong data-testid="hero-inspector-source">{item.sourceTitle}</strong>
                <small>{item.badge}</small>
              </div>
              <div className="source-meta">{item.subhead}</div>
              <h3>{item.section}</h3>
              <p>{item.contextBefore}</p>
              <div data-testid="hero-active-quote">
                <mark data-testid="hero-inspector-quote"><span key={activeCitation}>{item.activeQuote}</span></mark>
              </div>
              <p>{item.contextAfter}</p>
              <small className="excerpt-caption">{item.label}</small>
            </article>
          </div>
        </div>
      </div>
    </section>
  );
}
