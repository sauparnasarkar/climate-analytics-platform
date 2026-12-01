const CSS = `
/* The prompt bar lays this group out in a flex row, where an item is by default no narrower than its content: the row of chips below would then widen the whole page. */
.ask-chips-group { min-width: 0; }
.ask-chips { display: flex; flex-wrap: wrap; gap: 8px; margin: 0; padding: 0; list-style: none; }
.ask-chip { font: inherit; font-size: 13px; line-height: 1.3; padding: 6px 12px; color: inherit; cursor: pointer; background: transparent; border: 1px solid var(--syn-color-border-emphasis); border-radius: 16px; text-align: left; }
.ask-chip:hover { border-color: var(--syn-color-focus-ring); }
.ask-chip:focus-visible { outline: 2px solid var(--syn-color-focus-ring); outline-offset: 2px; }
@media (max-width: 768px) {
  /* one row that scrolls sideways, each chip inside a 44px tap row */
  .ask-chips { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; padding-bottom: 2px; }
  .ask-chips li { flex: none; display: flex; align-items: center; min-height: 44px; }
  .ask-chip { min-height: 36px; white-space: nowrap; }
}
`;

/** Up to three follow-up prompts above the docked input: prompts, not links. Like the starter cards they PREFILL the input and focus
 * it rather than sending (the original design would send, one behaviour is used for every prompt the system offers). */
export function FollowUpChips({ prompts, onSelect }: { prompts: string[]; onSelect: (prompt: string) => void }) {
  if (prompts.length === 0) return null;
  return (
    <div role="group" aria-label="Suggested follow-up questions" className="ask-chips-group">
      <style>{CSS}</style>
      <ul className="ask-chips">
        {prompts.map((prompt) => (
          <li key={prompt}>
            <button type="button" className="ask-chip" onClick={() => onSelect(prompt)}>
              {prompt}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
