import { useEffect, useRef, useState } from 'react';
import { Link, Outlet, useLocation } from 'react-router-dom';
import { Footer, BackToTop, Text, useIsMobile } from '@syena/ds';

import { AskAgentLink } from '../components/AskAgentLink';
import { MobileMenuButton } from '../components/MobileMenuButton';
import { SettingsMenu } from '../components/settings/SettingsMenu';
import { SettingsPanel } from '../components/settings/SettingsPanel';
import { PHONE_LANDSCAPE_QUERY, TABLET_QUERY, useMediaQuery } from '../hooks/useMediaQuery';
import { useRouteAnnouncements } from '../hooks/useRouteAnnouncements';
import { FOOTER_COPYRIGHT, LANDING_NAV_FOOTER_IDS, NAV_ITEMS, PRIVACY_ITEM, PRODUCT_NAME, RAIL_PRODUCT_NAME } from '../navigation';

const linkStyle = { color: 'inherit', textDecoration: 'none', fontSize: 14, whiteSpace: 'nowrap' } as const;

/** Layout for the landing page at '/' (SPEC.md §5.25): a top nav instead of the
 * dashboard's sidebar, using the app's exact nav labels. Below 768px (same breakpoint as
 * SidebarNav, via the design system's own useIsMobile) the nav collapses behind a menu button. */
export function LandingLayout() {
  const mainRef = useRef<HTMLElement>(null);
  // Portrait or landscape, a phone gets the same compact header: narrow screens (useIsMobile) and phones turned sideways. A tablet gets it too, below the width where the six nav links no longer fit on one line.
  // Both hooks run on every render (a `||` would skip the second while the first is true, and rotating the phone would change the hook count).
  const narrow = useIsMobile();
  const landscapePhone = useMediaQuery(PHONE_LANDSCAPE_QUERY);
  const tablet = useMediaQuery(TABLET_QUERY);
  const isMobile = narrow || landscapePhone || tablet;
  const [menuOpen, setMenuOpen] = useState(false);
  const { pathname } = useLocation();
  useRouteAnnouncements(mainRef);

  // Close the menu on navigation, and on Escape.
  useEffect(() => setMenuOpen(false), [pathname]);
  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setMenuOpen(false);
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [menuOpen]);

  // Desktop top nav omits the pages the footer carries; the phone menu below lists them all.
  const topNavItems = NAV_ITEMS.filter((item) => !(LANDING_NAV_FOOTER_IDS as readonly string[]).includes(item.id));
  const footerLinks = [...NAV_ITEMS.filter((item) => (LANDING_NAV_FOOTER_IDS as readonly string[]).includes(item.id)), PRIVACY_ITEM].map((item) => ({
    label: item.label,
    // Footer renders plain anchors, not router Links, so the base path (basename) is added here.
    href: `${import.meta.env.BASE_URL}${item.path.slice(1)}`,
  }));
  const navLinks = topNavItems.map((item) => (
    <Link key={item.id} to={item.path} style={linkStyle}>{item.label}</Link>
  ));
  const askLink = <AskAgentLink />;


  return (
    <div
      className="app-shell"
      style={{
        display: 'flex',
        flexDirection: 'column',
        // 100dvh (via the .app-shell rule below) tracks the visible viewport; 100vh is the fallback
        // -- same reasoning as DashboardLayout's shell.
        minHeight: '100vh',
        boxSizing: 'border-box',
        background: 'var(--syn-color-surface-base)',
        color: 'var(--syn-color-text-secondary)',
        fontFamily: 'var(--syn-family-ui)',
        paddingTop: 'env(safe-area-inset-top, 0px)',
        paddingBottom: 'env(safe-area-inset-bottom, 0px)',
        paddingLeft: 'env(safe-area-inset-left, 0px)',
        paddingRight: 'env(safe-area-inset-right, 0px)',
      }}
    >
      <style>{`.app-shell { min-height: 100dvh; }
/* Header and mobile-menu bottom line: same visible colour as the banner lines -- divider-weak is lighter than the tinted light-theme page behind it. */
.landing-nav { display: flex; flex-wrap: nowrap; gap: 20px; }
.landing-header-line { border-bottom: 1px solid var(--syn-color-border-emphasis); border-bottom-color: color-mix(in srgb, var(--syn-color-text-muted) 55%, transparent); }`}</style>
      <a
        href="#main-content"
        style={{
          position: 'absolute', left: 8, top: 8, zIndex: 100, padding: '8px 16px',
          background: 'var(--syn-color-surface-raised)', color: 'var(--syn-color-text-secondary)',
          transform: 'translateY(-200%)',
        }}
        onFocus={(e) => (e.currentTarget.style.transform = 'translateY(0)')}
        onBlur={(e) => (e.currentTarget.style.transform = 'translateY(-200%)')}
      >
        Skip to main content
      </a>
      <header
        className="landing-header-line"
        style={{
          position: 'relative', display: 'flex', alignItems: 'center', gap: 24, minHeight: 68, boxSizing: 'border-box',
          padding: isMobile ? '0 16px' : '0 clamp(16px, 5.5vw, 80px)',
          background: 'var(--syn-color-surface-raised)',
        }}
      >
        {/* minWidth: 0 + an ellipsis on the name: at 320px (and at 400% zoom) the nowrap wordmark used to push
            the Menu button 28px off-screen and give the page a horizontal scrollbar (WCAG 1.4.10). The name now shrinks and truncates instead, as the dashboard header's already does. Compact
            header only. The wordmark is the short name everywhere; the full name stays the link's accessible name and its tooltip. */}
        <Link to="/" aria-label={PRODUCT_NAME} title={PRODUCT_NAME} style={{ ...linkStyle, display: 'flex', alignItems: 'center', gap: 10, minWidth: isMobile ? 0 : undefined, flexShrink: isMobile ? 1 : 0, fontWeight: 600, fontSize: 'clamp(0.875rem, 3.9vw, 1.0625rem)', whiteSpace: 'nowrap' }}>
          <img src="/favicon.svg" alt="" width={28} height={28} style={{ display: 'block', flexShrink: 0 }} />
          <span style={{ minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis' }}>{RAIL_PRODUCT_NAME}</span>
        </Link>
        {isMobile ? (
          <div style={{ marginLeft: 'auto', flexShrink: 0 }}>
            <MobileMenuButton open={menuOpen} onClick={() => setMenuOpen((o) => !o)} controls="landing-menu" />
            {menuOpen && (
              <nav
                id="landing-menu"
                aria-label="Primary"
                className="landing-header-line"
                style={{
                  position: 'absolute', left: 0, right: 0, top: '100%', zIndex: 50, display: 'flex', flexDirection: 'column', gap: 4, padding: 16,
                  // The settings sections sit inline below the links, so on a short screen the menu scrolls instead of running off it.
                  maxHeight: 'calc(100dvh - 68px)', overflowY: 'auto',
                  background: 'var(--syn-color-surface-raised)',
                }}
              >
                {NAV_ITEMS.map((item) => (
                  <Link key={item.id} to={item.path} style={{ ...linkStyle, padding: '12px 4px', fontSize: 16 }}>{item.label}</Link>
                ))}
                <div style={{ display: 'flex', gap: 12, alignItems: 'center', paddingTop: 12, flexWrap: 'wrap' }}>{askLink}</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 16, marginTop: 12, paddingTop: 16, borderTop: '1px solid var(--syn-color-border-default)' }}>
                  <Text as="h2" type="title-sm">Settings</Text>
                  <SettingsPanel />
                </div>
              </nav>
            )}
          </div>
        ) : (
          <>
            <nav aria-label="Primary" className="landing-nav">{navLinks}</nav>
            <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 12 }}>
              {askLink}
              {/* After Ask the Agent, at the far right: the panel is right-aligned to it, and Tab goes through the nav, Ask the Agent, then Settings. */}
              <SettingsMenu />
            </div>
          </>
        )}
      </header>
      <main id="main-content" ref={mainRef} tabIndex={-1} style={{ flex: 1, minWidth: 0 }}>
        <Outlet />
      </main>
      <Footer copyright={FOOTER_COPYRIGHT} links={footerLinks} />
      <BackToTop targetId="main-content" avoidSelector="footer" />
    </div>
  );
}
