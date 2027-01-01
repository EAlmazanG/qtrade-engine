'use client';

import Link from 'next/link';
import { Capabilities } from '../capabilities';
import { PageTitle, useLocale } from '../locale';

export default function BotsPage() {
  const { t } = useLocale();
  return (
    <>
      <header className="research-header">
        <PageTitle name="Paper bots" />
        <Capabilities />
      </header>
      <section className="paper-locked">
        <h2>{t('Panel disconnected')}</h2>
        <Link href="/bots/access">{t('Configure panel access')} →</Link>
      </section>
    </>
  );
}
