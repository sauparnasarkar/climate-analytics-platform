import type { ReactNode } from 'react';
import { PageChrome } from '../layouts/PageChrome';
import { READING_MEASURE } from '../lib/readingMeasure';

/** Change this with every change to the text below. */
const LAST_UPDATED = '23 December 2026';
const CONTACT = 'privacy@syena.io';

const prose = { margin: 0, maxWidth: READING_MEASURE } as const;

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <h2 className="syn-title-md" style={{ margin: 0 }}>{title}</h2>
      {children}
    </section>
  );
}

/** What the site records about a visitor (route /privacy). Each statement describes what the services do today: change it with them (SPEC.md §5.40). */
export default function PrivacyPage() {
  return (
    <div className="syn-text-md" style={{ display: 'flex', flexDirection: 'column', gap: 28 }}>
      <PageChrome title="Privacy" purpose="What this site records when you visit, who handles it, and for how long." />
      <p style={prose}>Degrees of Carbon is a Syena project run by Sauparna Sarkar.</p>
      <Section title="Visits">
        <p style={prose}>
          We log your IP address, the time and the data each page asks for (such as the countries you pick), to run and protect the site. These logs are deleted after about 30 days.
          Your settings, such as the theme and your default countries, stay in your browser. We don’t ask for your name, email or any account. In our logs, your IP address is the only
          thing that identifies you, unless an error report includes personal details you typed in a question.
        </p>
      </Section>
      <Section title="Questions to the agent">
        <p style={prose}>
          To answer a question, we send it to an AI model with the earlier questions and answers in the same conversation. Depending on how the site is set up, that model runs on
          our own computer or is Anthropic’s Claude, reached through Anthropic’s API, so Anthropic may process your
          question under its own terms and privacy policy. You can’t choose which is used, so please don’t include
          personal details.
        </p>
        <p style={prose}>
          We don’t keep the text of your questions. The conversation is held in memory while the service runs, so that follow-up questions work. If something fails, the error report
          may include part of a question; it is deleted after about 30 days. For each question we also record its general shape, such as
          the kind of data it asked for, the countries and years, and whether it was answered, but not its text or anything that identifies you on its own. These records are kept for up to
          12 months. We also count questions about places and
          groups the data doesn’t cover, without recording who asked.
        </p>
      </Section>
      <Section title="Cloudflare">
        <p style={prose}>
          The site is delivered and protected by Cloudflare. All traffic passes through it, including your IP address and your questions. Cloudflare may set security cookies and
          collect technical data under its own{' '}
          <a href="https://www.cloudflare.com/privacypolicy/" style={{ color: 'inherit' }}>privacy policy</a>.
        </p>
      </Section>
      <Section title="Contact">
        <p style={prose}>Questions about this notice, or about data we hold on you: <a href={`mailto:${CONTACT}`} style={{ color: 'inherit' }}>{CONTACT}</a></p>
        <p style={{ ...prose, color: 'var(--syn-color-text-muted)' }}>Last updated {LAST_UPDATED}</p>
      </Section>
    </div>
  );
}
