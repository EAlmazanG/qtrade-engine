'use client';
import { useLocale } from './locale';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useRef, useState } from 'react';

const groups = [
  {
    name: 'Research',
    links: [
      ['/patterns', 'Patterns', '∿'],
      ['/', 'Backtesting', '↗'],
      ['/experiments', 'Experiments', '≋'],
      ['/compare', 'Compare', '⇄'],
    ],
  },
  {
    name: 'Market data',
    links: [
      ['/assets', 'Assets', '◫'],
      ['/connections', 'Connections', '⌁'],
      ['/storage', 'Storage', '▤'],
    ],
  },
  { name: 'Operations', links: [['/bots', 'Paper bots', '◎']] },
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
          <div key={group.name}>
            <p>{t(group.name)}</p>
            {group.links.map(([href, label, icon]) => (
              <Link
                key={href}
                href={href}
                prefetch={href === '/bots' ? false : undefined}
                aria-current={path === href ? 'page' : undefined}
                onClick={() => setExpanded(false)}
              >
                <span aria-hidden="true">{icon}</span>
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
