'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';

const sections = [
  ['/', 'Backtesting'],
  ['/compare', 'Compare'],
  ['/experiments', 'Experiments'],
  ['/bots', 'Bots'],
  ['/connections', 'Connections'],
] as const;

export function WorkspaceNav() {
  const section = usePathname();
  return (
    <header className="workspace-header">
      <div className="workspace-header-inner">
        <Link
          href="/"
          className="workspace-wordmark"
          aria-label="qtrade-engine home"
        >
          qtrade<span> / </span>engine
        </Link>
        <nav className="workspace-nav" aria-label="Workspace">
          {sections.map(([path, label]) => (
            <Link
              key={path}
              href={path}
              prefetch={path === '/bots' ? false : undefined}
              aria-current={section === path ? 'page' : undefined}
            >
              {label}
            </Link>
          ))}
        </nav>
        <span className="workspace-local">Local workspace</span>
      </div>
    </header>
  );
}
