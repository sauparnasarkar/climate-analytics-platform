import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import PrivacyPage from './PrivacyPage';

describe('PrivacyPage', () => {
  it('covers the IP address, the 30-day limit, Anthropic, Cloudflare, a contact and a date', () => {
    const { container } = render(<PrivacyPage />);
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual(['Visits', 'Questions to the agent', 'Cloudflare', 'Contact']);
    expect(screen.getByRole('link', { name: 'privacy@syena.io' })).toHaveAttribute('href', 'mailto:privacy@syena.io');
    for (const said of [/log your IP address/, /deleted after about 30 days/, /Anthropic may process your question/, /You can’t choose which is used/, /protected by Cloudflare/, /Last updated \d+ \w+ 20\d\d/]) {
      expect(container).toHaveTextContent(said);
    }
  });
});
