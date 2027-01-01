'use client';

import Link from 'next/link';
import { PageTitle, useLocale } from '../../locale';

export default function AccessPage() {
  const { t } = useLocale();
  return (
    <header className="research-header">
      <PageTitle name="Panel access" />
      <Link className="open-bots" href="/bots">
        {t('Open paper bots')} →
      </Link>
    </header>
  );
}
