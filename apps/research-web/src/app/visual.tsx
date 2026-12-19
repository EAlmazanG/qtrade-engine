import { useLocale } from './locale';
import { Hint } from './parameter';

export function Guide({ title, text }: { title: string; text: string }) {
  const { t } = useLocale();
  return (
    <h3 className="param-label">
      {t(title)}
      <Hint label={title} text={text} />
    </h3>
  );
}

export function Bar({
  value,
  limit,
  loss = false,
}: {
  value: number;
  limit: number;
  loss?: boolean;
}) {
  const size = limit > 0 ? (Math.abs(value) / limit) * 50 : 0;
  return (
    <span aria-hidden="true" className="axis">
      <i
        style={{
          left: (value < 0 ? 50 - size : 50) + '%',
          width: size + '%',
          background: loss || value < 0 ? '#b24d32' : 'var(--accent)',
        }}
      />
    </span>
  );
}

export function Pager({
  count,
  start,
  size,
  move,
}: {
  count: number;
  start: number;
  size: number;
  move: (n: number) => void;
}) {
  const { t } = useLocale();
  if (count <= size) return null;
  return (
    <div className="page-controls">
      {count > size * 2 && (
        <button type="button" disabled={!start} onClick={() => move(0)}>
          {t('First')}{' '}
        </button>
      )}
      <button
        type="button"
        disabled={!start}
        onClick={() => move(start - size)}
      >
        {t('Previous')}{' '}
      </button>
      <span>
        {start + 1}–{Math.min(count, start + size)} {t('of')} {count}
      </span>
      <button
        type="button"
        disabled={start + size >= count}
        onClick={() => move(start + size)}
      >
        {t('Next')}{' '}
      </button>
      {count > size * 2 && (
        <button
          type="button"
          disabled={start + size >= count}
          onClick={() => move(Math.floor((count - 1) / size) * size)}
        >
          {t('Last')}{' '}
        </button>
      )}
    </div>
  );
}
