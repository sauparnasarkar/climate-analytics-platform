import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import PrivacyPage from './PrivacyPage';

describe('PrivacyPage', () => {
  it('says who runs the site, and covers the IP address, the 30-day limit, Anthropic, Cloudflare, a contact and a date', () => {
    const { container } = render(<PrivacyPage />);
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual(['Visits', 'Questions to the agent', 'Cloudflare', 'Contact']);
    expect(screen.getByRole('link', { name: 'privacy@syena.io' })).toHaveAttribute('href', 'mailto:privacy@syena.io');
    for (const said of [/log your IP address/, /deleted after about 30 days/, /Degrees of Carbon is a Syena project run by Sauparna Sarkar\./, /your IP address is the only thing that identifies you, unless an error report includes personal details you typed in a question\./, /Anthropic may process your question under its own terms and privacy policy\./, /You can’t choose which is used/, /we also record its general shape, such as the kind of data it asked for, the countries and years, and whether it was answered, but not its text or anything that identifies you on its own\. These records are kept for up to 12 months\./, /We don’t keep the text of your questions\./, /protected by Cloudflare/, /Last updated \d+ \w+ 20\d\d/]) {
      expect(container).toHaveTextContent(said);
    }
  });
});
