import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useRef } from 'react';
import { useRouteAnnouncements } from '../hooks/useRouteAnnouncements';
import { Link, MemoryRouter, Route, Routes } from 'react-router-dom';
import { AskThreadProvider } from '../agent/AskThreadProvider';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppShell } from '@syena/ds';
import { PageChromeContext } from '../layouts/PageChrome';
import { AgentPage } from './AgentPage';
import { purposeFor } from '../agent/purpose';
import { useAgentStream } from '../agent/useAgentStream';
import { useCoverage } from '../hooks/useCoverage';
import type { AgentQueryResult } from '../agent/types';
import { stubSeriesColour } from '../test/slotColours';

// jsdom cannot resolve the theme's slot colours; a fixed colour per slot stands in (src/test/slotColours.ts).
vi.mock('@syena/ds', async (orig) => ({ ...(await orig<typeof import('@syena/ds')>()), useSeriesColour: (slot: number) => stubSeriesColour(slot) }));

vi.mock('../agent/useAgentStream', () => ({ useAgentStream: vi.fn() }));

// The subtitle's two start years come from the API (/coverage); a fixed answer stands in.
vi.mock('../hooks/useCoverage', () => ({ useCoverage: vi.fn() }));
function stubCoverage(data: { emissions_start: number; temperature_start: number | null } | null = { emissions_start: 1990, temperature_start: 1850 }) {
  vi.mocked(useCoverage).mockReturnValue({ data, error: null, loading: false });
}

// This page never renders a real chart/grid in these tests (results below are widget-free or
// use get_methodology_notes' plain-text path), so no design system chart/grid stubbing is
// needed here -- WidgetRenderer.test.tsx already covers per-tool prop mapping directly.

// PromptBar calls the design system's useReducedMotion during render -- jsdom has no
// window.matchMedia at all. Same pattern as CountryProfilePage.test.tsx/ForecastsPage.test.tsx.
function mockReducedMotion(matches: boolean) {
  vi.stubGlobal(
    'matchMedia',
    vi.fn().mockImplementation((query: string) => ({
      matches: query === '(prefers-reduced-motion: reduce)' ? matches : false,
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
}

function stubStream(overrides: Partial<ReturnType<typeof useAgentStream>>) {
  vi.mocked(useAgentStream).mockReturnValue({
    submit: vi.fn(),
    progress: null,
    result: null,
    error: null,
    threadFull: false,
    loading: false,
    reset: vi.fn(),
    ...overrides,
  });
}

function mutableStream(overrides: Partial<ReturnType<typeof useAgentStream>> = {}) {
  const state: ReturnType<typeof useAgentStream> = {
    submit: vi.fn(),
    progress: null,
    result: null,
    error: null,
    threadFull: false,
    loading: false,
    reset: vi.fn(),
    ...overrides,
  };
  vi.mocked(useAgentStream).mockImplementation(() => state);
  return state;
}

beforeEach(() => {
  mockReducedMotion(false);
  stubCoverage();
  // jsdom's scrollTo only logs "not implemented"; the page scrolls to the bottom when a question is sent.
  vi.stubGlobal('scrollTo', vi.fn());
});

afterEach(() => {
  vi.clearAllMocks();
});


function page() {
  return (
    <MemoryRouter>
      <AskThreadProvider>
        <AgentPage />
      </AskThreadProvider>
    </MemoryRouter>
  );
}

function renderPage() {
  return render(page());
}

function resultOf(overrides: Partial<AgentQueryResult> = {}): AgentQueryResult {
  return { thread_id: 't1', widgets: [], response_text: 'Some answer.', scope_notes: [], suggested_prompts: [], percent: 100, ...overrides };
}

const METHOD_WIDGET = { intent: 'text' as const, chart_kind: null, title: 'Methodology', as_of: null, source_tool_call: 'get_methodology_notes:{}', props: { data_provenance: 'OWID CO2 dataset.' } };

describe('AgentPage', () => {
  it('shows the empty state: title, hint, three category columns with a NEW tag on Climate outcomes', () => {
    stubStream({});
    renderPage();
    expect(screen.getByRole('heading', { name: 'Ask about emissions and climate outcomes' })).toBeInTheDocument();
    expect(screen.getByText(/Enter to send · Shift \+ Enter for a new line/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'How questions are handled' })).toHaveAttribute('href', '/privacy');
    for (const name of ['Historical trends', 'Climate outcomes', 'Forecasts']) {
      expect(screen.getByRole('region', { name })).toBeInTheDocument();
    }
    expect(screen.queryByText('NEW')).not.toBeInTheDocument(); // no column is tagged new
    for (const name of ['Historical trends', 'Climate outcomes', 'Forecasts']) {
      expect(within(screen.getByRole('region', { name })).getAllByRole('button')).toHaveLength(2);
    }
  });

  it('prefills a starter card on click, focuses the textarea, and does not submit', async () => {
    const submit = vi.fn();
    stubStream({ submit });
    const user = userEvent.setup();
    renderPage();
    const prompt = 'What are the top 10 forecasted emitters in 2040?';
    await user.click(screen.getByText(prompt));
    expect(submit).not.toHaveBeenCalled();
    const textarea = screen.getByDisplayValue(prompt);
    expect(textarea).toHaveFocus();
  });

  it('shows the question heading, progress and a skeleton while loading', async () => {
    const stream = mutableStream();
    const user = userEvent.setup();
    const { rerender } = renderPage();
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'China trends{Enter}');
    stream.loading = true;
    stream.progress = { label: 'Fetching historical emissions for China', percent: 30 };
    rerender(page());
    expect(screen.getByRole('heading', { level: 2, name: 'China trends' })).toBeInTheDocument();
    expect(screen.getByText('Fetching historical emissions for China')).toBeInTheDocument();
    expect(screen.getByRole('status', { name: 'Loading the answer' })).toBeInTheDocument();
  });

  it('scrolls to the bottom when a question is sent, once, and not again for progress or the answer', async () => {
    const scrollTo = vi.fn();
    vi.stubGlobal('scrollTo', scrollTo);
    const stream = mutableStream();
    const user = userEvent.setup();
    const { rerender } = renderPage();
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'China trends{Enter}');
    expect(scrollTo).not.toHaveBeenCalled();
    stream.loading = true;
    stream.progress = { label: 'Fetching', percent: 10 };
    rerender(page());
    await waitFor(() => expect(scrollTo).toHaveBeenCalledTimes(1));
    expect(scrollTo).toHaveBeenCalledWith({ top: document.documentElement.scrollHeight, behavior: 'smooth' });
    stream.progress = { label: 'Fetching', percent: 60 };
    rerender(page());
    expect(scrollTo).toHaveBeenCalledTimes(1);
  });

  it('scrolls instantly to the bottom under reduced motion', async () => {
    mockReducedMotion(true);
    const scrollTo = vi.fn();
    vi.stubGlobal('scrollTo', scrollTo);
    const stream = mutableStream();
    const user = userEvent.setup();
    const { rerender } = renderPage();
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'China trends{Enter}');
    stream.loading = true;
    rerender(page());
    await waitFor(() => expect(scrollTo).toHaveBeenCalledWith(expect.objectContaining({ behavior: 'auto' })));
  });

  it('submits a typed question, shows it as an h2 with its category once the answer lands, and keeps earlier answers in order', async () => {
    const stream = mutableStream();
    const user = userEvent.setup();
    const { rerender } = renderPage();
    const input = screen.getByLabelText('Ask about climate emissions');

    await user.type(input, 'What are the top 10 forecasted emitters in 2040?{Enter}');
    expect(stream.submit).toHaveBeenCalledWith('What are the top 10 forecasted emitters in 2040?', null);
    stream.result = resultOf({ widgets: [METHOD_WIDGET], response_text: 'First answer.', follow_up_prompts: ['Why?'] });
    rerender(page());
    expect(screen.getByRole('heading', { level: 2, name: 'What are the top 10 forecasted emitters in 2040?' })).toBeInTheDocument();
    expect(screen.getByText('Forecasts')).toBeInTheDocument();

    await user.type(screen.getByLabelText('Ask about climate emissions'), 'Second question{Enter}');
    expect(stream.submit).toHaveBeenLastCalledWith('Second question', 't1');
    stream.result = resultOf({ thread_id: 't1', widgets: [METHOD_WIDGET], response_text: 'Second answer.' });
    rerender(page());
    const headings = screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent);
    expect(headings).toEqual(['What are the top 10 forecasted emitters in 2040?', 'Second question']);
  });

  it('shows follow-up chips that prefill (not send), and "+ New question" returns to the empty state', async () => {
    const stream = mutableStream();
    const user = userEvent.setup();
    const { rerender } = renderPage();
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'Q1{Enter}');
    stream.result = resultOf({ widgets: [METHOD_WIDGET], follow_up_prompts: ['How has the mix changed?'] });
    rerender(page());

    const submitCalls = vi.mocked(stream.submit).mock.calls.length;
    await user.click(screen.getByRole('button', { name: 'How has the mix changed?' }));
    expect(vi.mocked(stream.submit).mock.calls.length).toBe(submitCalls);
    expect(screen.getByDisplayValue('How has the mix changed?')).toHaveFocus();

    vi.mocked(stream.reset).mockImplementation(() => {
      stream.result = null;
    });
    await user.click(screen.getByRole('button', { name: '+ New question' }));
    expect(stream.reset).toHaveBeenCalled();
    rerender(page());
    expect(screen.getByRole('heading', { name: 'Ask about emissions and climate outcomes' })).toBeInTheDocument();
  });

  it('offers a new conversation when the thread is full, and asks the refused question there', async () => {
    const stream = mutableStream();
    vi.mocked(stream.reset).mockImplementation(() => {
      stream.result = null;
      stream.error = null;
      stream.threadFull = false;
    });
    const user = userEvent.setup();
    const { rerender } = renderPage();
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'First question{Enter}');
    stream.result = resultOf({ thread_id: 't1', widgets: [METHOD_WIDGET] });
    rerender(page());
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'One too many{Enter}');
    expect(stream.submit).toHaveBeenLastCalledWith('One too many', 't1');
    stream.error = 'This conversation has reached its length limit -- start a new question to keep going.';
    stream.threadFull = true;
    rerender(page());
    expect(screen.queryByRole('button', { name: 'Try again' })).toBeNull();

    await user.click(screen.getByRole('button', { name: 'Start a new conversation' }));
    rerender(page());

    expect(stream.reset).toHaveBeenCalled();
    expect(stream.submit).toHaveBeenLastCalledWith('One too many', null);
    expect(screen.queryByRole('heading', { level: 2, name: 'First question' })).toBeNull();
    expect(screen.getByLabelText('Ask about climate emissions')).toHaveValue('');
  });

  it('renders deep links as in-app links carrying the route as given', async () => {
    const stream = mutableStream();
    const user = userEvent.setup();
    const { rerender } = renderPage();
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'Q1{Enter}');
    stream.result = resultOf({ widgets: [METHOD_WIDGET], follow_up_links: [{ label: 'Open in Climate Correlation', route: '/climate-correlation#scenarios' }] });
    rerender(page());
    expect(screen.getByRole('link', { name: /Open in Climate Correlation/ })).toHaveAttribute('href', '/climate-correlation#scenarios');
  });

  it('shows a stream error with Try again, resubmits the same question, and restores the typed text', async () => {
    const stream = mutableStream();
    const user = userEvent.setup();
    const { rerender } = renderPage();
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'My question{Enter}');
    stream.error = 'Connection to the agent failed.';
    rerender(page());
    expect(screen.getByText('Connection to the agent failed.')).toBeInTheDocument();
    // A failure here is red and assertive, with Try again, and never the amber notice about saved data.
    expect(screen.getByRole('alert')).toHaveTextContent('Connection to the agent failed.');
    expect(screen.queryByText(/saved data/)).toBeNull();
    expect(screen.getByDisplayValue('My question')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(stream.submit).toHaveBeenLastCalledWith('My question', null);
  });

  it('off-topic/opinion results (no widgets) render as an alert with "Try instead" tiles that prefill', async () => {
    const submit = vi.fn();
    const stream = mutableStream({ submit });
    const user = userEvent.setup();
    const { rerender } = renderPage();
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'Who is right?{Enter}');
    stream.result = resultOf({ response_text: "I can't offer opinions.", suggested_prompts: ['How has growth changed in China?'] });
    rerender(page());
    expect(screen.getByText("I can't offer opinions.")).toBeInTheDocument();
    await user.click(screen.getByText('How has growth changed in China?'));
    expect(screen.getByDisplayValue('How has growth changed in China?')).toHaveFocus();
    expect(submit).toHaveBeenCalledTimes(1);
  });

  it('renders scope_notes, the lead and the KPI row for a data answer', async () => {
    const stream = mutableStream();
    const user = userEvent.setup();
    const { rerender } = renderPage();
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'China?{Enter}');
    stream.result = resultOf({
      widgets: [METHOD_WIDGET],
      response_text: 'China emitted 12,289 Mt of CO₂ in 2024.',
      scope_notes: ['Capped to the 10 highest-value countries.'],
      kpis: [{ label: 'CO₂ emissions', value: 12289, unit: 'Mt', decimals: 0, year: 2024, sub: 'Largest of 215 countries', series: null }],
    });
    rerender(page());
    expect(screen.getByText('Capped to the 10 highest-value countries.')).toBeInTheDocument();
    expect(screen.getByText('China emitted 12,289 Mt of CO₂ in 2024.')).toBeInTheDocument();
    const cards = within(screen.getByRole('list', { name: 'Key figures' })).getAllByRole('listitem');
    expect(cards[0]).toHaveTextContent('CO₂ emissions · 2024');
    expect(screen.getByText('OWID CO2 dataset.')).toBeInTheDocument();
  });

  it('renders a context_reuse answer once, as markdown, not as an alert', async () => {
    const stream = mutableStream();
    const user = userEvent.setup();
    const { rerender } = renderPage();
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'More on India{Enter}');
    const text = '## India\n\n**India** is growing fast.';
    stream.result = resultOf({
      widgets: [{ intent: 'text', chart_kind: null, title: 'Answer', as_of: null, source_tool_call: 'context_reuse', props: { text } }],
      response_text: text,
    });
    rerender(page());
    expect(screen.getAllByText(/is growing fast/)).toHaveLength(1);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    // No alert-style notice either: the design system's alerts speak as a status, so no status may carry words (its own screen-reader live regions sit empty).
    expect(screen.queryAllByRole('status').filter((el) => el.textContent?.trim())).toHaveLength(0);
  });

  it('shows the answer about a place that is not in the data once, in its card, with no category label', async () => {
    const stream = mutableStream();
    const user = userEvent.setup();
    const { rerender } = renderPage();
    await user.type(screen.getByLabelText('Ask about climate emissions'), "What are Kosovo's CO2 emissions?{Enter}");
    const text = 'Kosovo is not in this dataset, so there is no figure for it here.';
    stream.result = resultOf({
      widgets: [{ intent: 'text', chart_kind: null, title: 'Answer', as_of: null, source_tool_call: 'not_covered', props: { text } }],
      response_text: text,
    });
    rerender(page());
    expect(screen.getAllByText(text)).toHaveLength(1);
    expect(screen.getByText('Answer')).toBeInTheDocument(); // the card's title, as for the agent's other text answers
    expect(screen.queryByText(/recognized yet/)).not.toBeInTheDocument();
    expect(screen.queryByText('Historical trends')).not.toBeInTheDocument();
  });

  it('keeps the thread when the page is left and opened again (in-memory, above the routes)', async () => {
    const stream = mutableStream();
    const user = userEvent.setup();
    const app = () => (
      <MemoryRouter initialEntries={['/ask']}>
        <AskThreadProvider>
          <Link to="/ask">ask</Link>
          <Link to="/elsewhere">elsewhere</Link>
          <Routes>
            <Route path="/ask" element={<AgentPage />} />
            <Route path="/elsewhere" element={<p>another page</p>} />
          </Routes>
        </AskThreadProvider>
      </MemoryRouter>
    );
    const { rerender } = render(app());
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'Q1{Enter}');
    stream.result = resultOf({ widgets: [METHOD_WIDGET], response_text: 'First answer.' });
    rerender(app());
    expect(screen.getByRole('heading', { level: 2, name: 'Q1' })).toBeInTheDocument();

    await user.type(screen.getByLabelText('Ask about climate emissions'), 'half typed');
    await user.click(screen.getByRole('link', { name: 'elsewhere' }));
    expect(screen.getByText('another page')).toBeInTheDocument();
    await user.click(screen.getByRole('link', { name: 'ask' }));

    expect(screen.getByRole('heading', { level: 2, name: 'Q1' })).toBeInTheDocument();
    expect(screen.getByText('First answer.')).toBeInTheDocument();
    expect(screen.getByDisplayValue('half typed')).toBeInTheDocument();
    // a question asked now continues the same thread
    await user.clear(screen.getByLabelText('Ask about climate emissions'));
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'Q2{Enter}');
    expect(stream.submit).toHaveBeenLastCalledWith('Q2', 't1');
  });

  it('captures an answer that lands while the user is on another page', async () => {
    const stream = mutableStream();
    const user = userEvent.setup();
    const app = () => (
      <MemoryRouter initialEntries={['/ask']}>
        <AskThreadProvider>
          <Link to="/ask">ask</Link>
          <Link to="/elsewhere">elsewhere</Link>
          <Routes>
            <Route path="/ask" element={<AgentPage />} />
            <Route path="/elsewhere" element={<p>another page</p>} />
          </Routes>
        </AskThreadProvider>
      </MemoryRouter>
    );
    const { rerender } = render(app());
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'Slow one{Enter}');
    stream.loading = true;
    rerender(app());
    await user.click(screen.getByRole('link', { name: 'elsewhere' }));
    stream.loading = false;
    stream.result = resultOf({ widgets: [METHOD_WIDGET], response_text: 'Landed while away.' });
    rerender(app());
    await user.click(screen.getByRole('link', { name: 'ask' }));
    expect(screen.getByRole('heading', { level: 2, name: 'Slow one' })).toBeInTheDocument();
    expect(screen.getByText('Landed while away.')).toBeInTheDocument();
  });

  it('restores the scroll position on return, after the layout resets it to the top', async () => {
    const stream = mutableStream();
    const user = userEvent.setup();
    const scrollTo = vi.fn();
    vi.stubGlobal('scrollTo', scrollTo);
    let y = 0;
    Object.defineProperty(window, 'scrollY', { configurable: true, get: () => y });
    // The same route-change scroll reset the real layout applies (useRouteAnnouncements), so the test fails if the restore does not outlast it.
    function Shell() {
      const ref = useRef<HTMLElement>(null);
      useRouteAnnouncements(ref);
      return (
        <main ref={ref} tabIndex={-1}>
          <Link to="/ask">ask</Link>
          <Link to="/elsewhere">elsewhere</Link>
          <Routes>
            <Route path="/ask" element={<AgentPage />} />
            <Route path="/elsewhere" element={<p>another page</p>} />
          </Routes>
        </main>
      );
    }
    const app = () => (
      <MemoryRouter initialEntries={['/ask']}>
        <AskThreadProvider>
          <Shell />
        </AskThreadProvider>
      </MemoryRouter>
    );
    const { rerender } = render(app());
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'Q1{Enter}');
    stream.result = resultOf({ widgets: [METHOD_WIDGET], response_text: 'First answer.' });
    rerender(app());

    y = 480;
    window.dispatchEvent(new Event('scroll'));
    await user.click(screen.getByRole('link', { name: 'elsewhere' }));
    y = 0;
    scrollTo.mockClear();
    await user.click(screen.getByRole('link', { name: 'ask' }));
    await waitFor(() => expect(scrollTo).toHaveBeenLastCalledWith(0, 480));
    vi.unstubAllGlobals();
    mockReducedMotion(false);
  });

  it('does not scroll back over an answer that lands before the queued restore frame', async () => {
    const stream = mutableStream();
    const user = userEvent.setup();
    const scrollTo = vi.fn();
    vi.stubGlobal('scrollTo', scrollTo);
    const frames = new Map<number, FrameRequestCallback>();
    let nextFrame = 1;
    vi.stubGlobal('requestAnimationFrame', (cb: FrameRequestCallback) => {
      frames.set(nextFrame, cb);
      return nextFrame++;
    });
    vi.stubGlobal('cancelAnimationFrame', (id: number) => frames.delete(id));
    let y = 0;
    Object.defineProperty(window, 'scrollY', { configurable: true, get: () => y });
    const app = () => (
      <MemoryRouter initialEntries={['/ask']}>
        <AskThreadProvider>
          <Link to="/ask">ask</Link>
          <Link to="/elsewhere">elsewhere</Link>
          <Routes>
            <Route path="/ask" element={<AgentPage />} />
            <Route path="/elsewhere" element={<p>another page</p>} />
          </Routes>
        </AskThreadProvider>
      </MemoryRouter>
    );
    const { rerender } = render(app());
    await user.type(screen.getByLabelText('Ask about climate emissions'), 'Q1{Enter}');
    stream.result = resultOf({ widgets: [METHOD_WIDGET], response_text: 'First answer.' });
    rerender(app());
    y = 480;
    window.dispatchEvent(new Event('scroll'));
    await user.click(screen.getByRole('link', { name: 'elsewhere' }));
    await user.click(screen.getByRole('link', { name: 'ask' }));
    expect(frames.size).toBeGreaterThan(0); // the restore is queued

    // a second answer lands before the frame runs
    stream.result = resultOf({ thread_id: 't1', widgets: [METHOD_WIDGET], response_text: 'Late answer.' });
    rerender(app());
    expect(screen.getByText('Late answer.')).toBeInTheDocument();
    scrollTo.mockClear();
    for (const cb of [...frames.values()]) cb(0);
    expect(scrollTo).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
    mockReducedMotion(false);
  });
});

describe('AgentPage description under its heading on a phone', () => {
  const shell = (compact: boolean) => (
    <MemoryRouter>
      <AskThreadProvider>
        <PageChromeContext.Provider value={{ set: () => {}, registerFilters: () => () => {}, slot: null }}><AppShell compact={compact} rail={null} topBar={null} analysisBar={null} strip={null} footer={null}><AgentPage /></AppShell></PageChromeContext.Provider>
      </AskThreadProvider>
    </MemoryRouter>
  );
  const DESCRIPTION = /Answers from country emissions since 1990, warming since 1850, atmospheric CO₂ and the platform's forecasts, and how they connect\. Every chart shows its source\./;

  it('in the compact shell writes its own copy under the heading, once', () => {
    stubStream({});
    render(shell(true));
    const copies = screen.getAllByText(DESCRIPTION);
    expect(copies).toHaveLength(1);
    const heading = screen.getByRole('heading', { level: 2, name: 'Ask about emissions and climate outcomes' });
    expect(heading.parentElement).toContainElement(copies[0]);
  });

  it('not in a wide shell (the analysis bar carries it there) and not outside a shell (the page chrome draws it)', () => {
    stubStream({});
    const { unmount } = render(shell(false));
    expect(screen.queryByRole('heading', { level: 2, name: 'Ask about emissions and climate outcomes' })?.parentElement?.textContent).not.toMatch(DESCRIPTION);
    unmount();
    render(page());
    expect(screen.getAllByText(DESCRIPTION)).toHaveLength(1);
  });
});

describe('the Ask page subtitle', () => {
  it('names both start years, read from the coverage the API reports', () => {
    expect(purposeFor(1990, 1850)).toBe("Answers from country emissions since 1990, warming since 1850, atmospheric CO₂ and the platform's forecasts, and how they connect. Every chart shows its source.");
    expect(purposeFor(1975, 1880)).toContain('country emissions since 1975, warming since 1880,');
  });

  it('leaves a "since" out rather than guessing it while the years are unknown or when one is missing', () => {
    expect(purposeFor(undefined, undefined)).toBe("Answers from country emissions, warming, atmospheric CO₂ and the platform's forecasts, and how they connect. Every chart shows its source.");
    expect(purposeFor(1990, null)).toContain('country emissions since 1990, warming, atmospheric');
  });

  it('shows the years the coverage hook returns, and the plain wording until it has any', () => {
    stubStream({});
    stubCoverage({ emissions_start: 1992, temperature_start: 1851 });
    const { unmount } = renderPage();
    expect(screen.getByText(/country emissions since 1992, warming since 1851,/)).toBeInTheDocument();
    unmount();
    stubCoverage(null);
    renderPage();
    expect(screen.getByText(/^Answers from country emissions, warming, atmospheric CO₂/)).toBeInTheDocument();
  });
});
