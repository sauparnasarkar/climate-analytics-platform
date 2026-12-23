import { useContext, useEffect, useId, useRef } from 'react';
import { Link } from 'react-router-dom';
import { Button, InlineAlert, Progress, PromptBar, Text, useReducedMotion, useShell } from '@syena/ds';
import { AnswerSection, QuestionHeading } from '../agent/AnswerSection';
import { AnswerSkeleton } from '../agent/AnswerSkeleton';
import { FollowUpChips } from '../agent/FollowUpChips';
import { StarterPromptColumns } from '../agent/StarterPromptColumns';
import { categoryFor } from '../agent/starterPrompts';
import { useAskThread } from '../agent/askThread';
import { useCoverage } from '../hooks/useCoverage';
import { purposeFor } from '../agent/purpose';
import { PRIVACY_ITEM } from '../navigation';
import { PageChrome, PageChromeContext } from '../layouts/PageChrome';

// The Ask the Agent page.
// Landing: a title, the input with its hint, and three columns of starter prompts under it. After the first question the input is pinned to the
// bottom with follow-up chips above it, and the answers stack above it in the order they were asked (the newest scrolls into view).

const COLUMN: React.CSSProperties = { width: '100%', maxWidth: 960, margin: '0 auto', boxSizing: 'border-box', padding: '0 24px' };

function PendingAnswer({ query, label, percent }: { query: string; label: string; percent: number }) {
  const headingId = useId();
  return (
    <section aria-busy="true" aria-labelledby={headingId} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <QuestionHeading query={query} category={categoryFor(query, [])} id={headingId} />
      <Progress value={percent} label={label} />
      <AnswerSkeleton />
    </section>
  );
}

function FailedAnswer({ query, message, actionLabel, onAction }: { query: string; message: string; actionLabel: string; onAction: () => void }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <QuestionHeading query={query} category={categoryFor(query, [])} id={headingId} />
      <InlineAlert variant="error">{message}</InlineAlert>
      <div>
        <Button variant="secondary" onClick={onAction}>
          {actionLabel}
        </Button>
      </div>
    </section>
  );
}

export function AgentPage() {
  // On a phone the analysis bar that carries the description is not on the page, so the page writes it under its own heading (inside the dashboard shell only).
  const compactShell = useShell()?.compact === true;
  const inChrome = useContext(PageChromeContext) != null;
  const phoneShell = compactShell && inChrome;
  // The conversation lives in AskThreadProvider (above the routes), so it survives navigating away and back.
  const { answers, pendingQuery, value, setValue, submit, retry, newQuestion, continueInNewThread, scrollYRef, progress, result, error, threadFull, loading } = useAskThread();
  const promptBarRef = useRef<HTMLTextAreaElement>(null);
  const newestRef = useRef<HTMLElement | null>(null);
  const reduceMotion = useReducedMotion();
  const coverage = useCoverage().data;
  const purpose = purposeFor(coverage?.emissions_start, coverage?.temperature_start);

  const hasSubmitted = answers.length > 0 || loading || error != null;

  // Coming back to a thread: put the page where it was left (and leave it there rather than scrolling to the newest answer, below). The position
  // is tracked while the page is open, not read at unmount (by then the page may already have shrunk and clamped scrollY). The restore waits a frame
  // because the layout's useRouteAnnouncements runs a passive effect AFTER this page's own and scrolls to the top on every route change.
  const restoreFrameRef = useRef(0);
  useEffect(() => {
    const onScroll = () => {
      scrollYRef.current = window.scrollY;
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    const saved = scrollYRef.current;
    if (saved > 0) restoreFrameRef.current = requestAnimationFrame(() => window.scrollTo(0, saved));
    return () => {
      window.removeEventListener('scroll', onScroll);
      cancelAnimationFrame(restoreFrameRef.current);
    };
  }, [scrollYRef]);

  // A NEW answer scrolls into view (the input is pinned below, so the newest answer is the last one). Instant under reduced motion; jsdom has no
  // scrollIntoView, hence the optional call. Answers already there when the page opened do not count as new.
  const answerCount = answers.length;
  const seenCountRef = useRef(answerCount);
  useEffect(() => {
    if (answerCount === seenCountRef.current) return;
    seenCountRef.current = answerCount;
    // A new answer landed before the queued restore fired: the restore would scroll away from it.
    cancelAnimationFrame(restoreFrameRef.current);
    if (answerCount > 0) newestRef.current?.scrollIntoView?.({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' });
  }, [answerCount, reduceMotion]);

  // Sending a question (the pinned bar at the bottom, "Ask a follow-up…") takes the page to the bottom, where the question and its progress appear:
  // without this the view stays on the previous answer and the new question starts below the fold. Only the moment loading starts counts, so a
  // progress update or the answer landing does not scroll again (the answer has its own scroll, above). Instant under reduced motion.
  const wasLoadingRef = useRef(loading);
  useEffect(() => {
    const started = loading && !wasLoadingRef.current;
    wasLoadingRef.current = loading;
    if (!started) return;
    cancelAnimationFrame(restoreFrameRef.current);
    window.scrollTo({ top: document.documentElement.scrollHeight, behavior: reduceMotion ? 'auto' : 'smooth' });
  }, [loading, reduceMotion]);

  // Prefill + focus, shared by the starter cards, the follow-up chips and the "Try instead" tiles: one behaviour for every prompt the page offers
  //. The user lands in the textarea with the prompt ready to edit or send.
  const prefillAndFocus = (prompt: string) => {
    setValue(prompt);
    promptBarRef.current?.focus();
  };

  const handleSubmit = submit;
  const handleRetry = retry;
  const handleNewQuestion = newQuestion;

  const latest = answers[answers.length - 1]?.result;
  const chips = hasSubmitted && !loading ? (latest?.follow_up_prompts ?? []) : [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24, minHeight: 'calc(100vh - 140px)', padding: hasSubmitted ? '16px 0 0' : '48px 24px' }}>
      <PageChrome title="Ask the Agent" purpose={purpose} ownsPurpose />
      {!hasSubmitted && (
        <div style={{ textAlign: 'center', margin: '0 auto', maxWidth: 680 }}>
          <Text as="h2" type="title-lg">Ask about emissions and climate outcomes</Text>
          {phoneShell ? <p className="syn-text-md" style={{ margin: '8px 0 0', color: 'var(--syn-color-text-muted)' }}>{purpose}</p> : null}
        </div>
      )}

      {hasSubmitted && (
        <>
          <div style={{ ...COLUMN, display: 'flex', justifyContent: 'flex-end' }}>
            <Button variant="ghost" onClick={handleNewQuestion}>
              + New question
            </Button>
          </div>
          <div style={{ ...COLUMN, display: 'flex', flexDirection: 'column', gap: 36, flex: 1 }}>
            {answers.map((entry, index) => (
              <AnswerSection
                key={entry.id}
                ref={index === answers.length - 1 ? newestRef : undefined}
                query={entry.query}
                result={entry.result}
                showSuggestedPrompts={entry.result === result && !loading}
                onSuggestedPromptClick={prefillAndFocus}
              />
            ))}
            {loading && pendingQuery && <PendingAnswer query={pendingQuery} label={progress?.label ?? 'Thinking…'} percent={progress?.percent ?? 0} />}
            {error && pendingQuery && !loading && (
              <FailedAnswer
                query={pendingQuery}
                message={error}
                actionLabel={threadFull ? 'Start a new conversation' : 'Try again'}
                onAction={threadFull ? continueInNewThread : handleRetry}
              />
            )}
          </div>
        </>
      )}

      <PromptBar
        ref={promptBarRef}
        value={value}
        onChange={setValue}
        onSubmit={handleSubmit}
        variant={hasSubmitted ? 'plain' : 'default'}
        pinned={hasSubmitted}
        loading={loading}
        ariaLabel="Ask about climate emissions"
        placeholder={hasSubmitted ? 'Ask a follow-up…' : 'Ask about emissions, warming or pathways…'}
        hint={hasSubmitted ? undefined : <>Enter to send · Shift + Enter for a new line<br />Please don’t include personal details. <Link to={PRIVACY_ITEM.path} style={{ color: 'inherit' }}>How questions are handled</Link></>}
        belowContent={hasSubmitted ? undefined : <StarterPromptColumns onSelect={prefillAndFocus} />}
        aboveContent={chips.length > 0 ? <FollowUpChips prompts={chips} onSelect={prefillAndFocus} /> : undefined}
      />
    </div>
  );
}
