'use client';
import { useLocale } from './locale';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useRef, useState } from 'react';

const groups = [
  {
    name: 'Research',
    links: [
      ['/patterns', 'Patterns', 'M2 12h4l4-9 4 18 4-9h4'],
      ['/', 'Backtesting', 'M3 3v18h18M6 15l5-6 4 3 6-8M16 4h5v5'],
      [
        '/experiments',
        'Experiments',
        'M9 3h6M10 3v7L4 20q0 1 1 1h14q1 0 1-1l-6-10V3M8 14h8',
      ],
      ['/compare', 'Compare', 'M3 7h17l-4-4M21 17H4l4 4'],
    ],
  },
  {
    name: 'Market data',
    links: [
      [
        '/assets',
        'Assets',
        'M5 3v4m-2 0h4v8H3zM5 15v4M12 5v6m-2 0h4v7h-4zM12 18v3M19 3v3m-2 0h4v6h-4zM19 12v5',
      ],
      [
        '/connections',
        'Connections',
        'M9 15l6-6M8 9l-3 3a5 5 0 0 0 7 7l3-3M16 15l3-3a5 5 0 0 0-7-7L9 8',
      ],
    ],
  },
  {
    name: 'Operations',
    links: [
      [
        '/bots',
        'Paper bots',
        'M12 3v4M6 7h12q3 0 3 3v7q0 3-3 3H6q-3 0-3-3v-7q0-3 3-3M9 12v2m6-2v2',
      ],
    ],
  },
  {
    name: 'Settings',
    links: [
      [
        '/bots/access',
        'Panel access',
        'M3 11h18v10H3zM7 11V7a5 5 0 0 1 10 0v4M12 15v2',
      ],
      [
        '/storage',
        'Storage',
        'M4 6a8 3 0 1 0 16 0 8 3 0 1 0-16 0v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0',
      ],
    ],
  },
] as const;

export function WorkspaceNav() {
  const { t, language, change } = useLocale();
  const toggle = useRef<HTMLButtonElement>(null);
  const path = usePathname();
  const [expanded, setExpanded] = useState(false);
  return (
    <header
      className="rail"
      onKeyDown={(event) => {
        if (event.key === 'Escape' && expanded) {
          setExpanded(false);
          toggle.current?.focus();
        }
      }}
    >
      <a
        className="skip-content"
        href="#workspace-title"
        onClick={() => setExpanded(false)}
      >
        {t('Skip to content')}
      </a>
      <Link
        href="/"
        className="brand"
        onClick={() => setExpanded(false)}
        aria-label={t('qtrade-engine home')}
      >
        <i aria-hidden="true" />
        qtrade<span>engine</span>
      </Link>
      <select
        className="language"
        aria-label={t('Language')}
        value={language}
        onChange={(event) => change(event.target.value === 'es' ? 'es' : 'en')}
      >
        <option value="en">English</option>
        <option value="es">Español</option>
      </select>
      <button
        ref={toggle}
        className="menu-toggle"
        aria-controls="sections"
        aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}
      >
        {expanded ? t('Close ×') : t('Menu ☰')}
      </button>
      <nav id="sections" aria-label={t('Workspace')} data-expanded={expanded}>
        {groups.map((group) => (
          <div key={group.name} role="group" aria-label={t(group.name)}>
            <p>{t(group.name)}</p>
            {group.links.map(([href, label, icon]) => (
              <Link
                key={href}
                href={href}
                prefetch={href === '/bots' ? false : undefined}
                aria-current={path === href ? 'page' : undefined}
                onClick={() => setExpanded(false)}
              >
                <svg
                  aria-hidden="true"
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.7"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d={icon} />
                </svg>
                {t(label)}
              </Link>
            ))}
          </div>
        ))}
      </nav>
      <small>{t('Local workspace')}</small>
    </header>
  );
}
