import { scenario } from './cost-scenarios';
import { useRef, useState } from 'react';
import { useLocale } from '../locale';
import { estimate, type Estimate } from './estimate';

type Props = {
  preview?: Estimate;
  text: string;
  bars: number;
  update: (text: string) => void;
};
const maximum = { max_replays: 10000, max_bar_work: 10000000 };
const metrics = [
  ['max_replays', 'replays', 'Replays', 'Replay limit'],
  ['max_bar_work', 'work', 'Bars processed', 'Bar limit'],
] as const;

export function validLimits(limits: typeof maximum) {
  return metrics.every(
    ([key]) =>
      Number.isSafeInteger(limits[key]) &&
      limits[key] >= 1 &&
      limits[key] <= maximum[key],
  );
}

function object(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function checkDraft(text: string, bars: number) {
  const plan = estimate(text, bars);
  if (!plan?.limits) return;
  const { limits, stress } = plan;
  const value: unknown = plan.value;
  if (
    !object(value) ||
    !object(value.parameters) ||
    !object(value.parameters.costs) ||
    !object(value.rules) ||
    !Number.isSafeInteger(value.rules.minimum_fills) ||
    typeof value.rules.maximum_drawdown !== 'string' ||
    typeof value.parameters.initial_cash !== 'string' ||
    typeof value.parameters.order_quantity !== 'string' ||
    !['commission_bps', 'minimum_fee', 'spread_bps', 'slippage_bps'].every(
      (key) =>
        object(value.parameters) &&
        object(value.parameters.costs) &&
        typeof value.parameters.costs[key] === 'string',
    ) ||
    'thresholds' in value === 'period_grid' in value ||
    !Array.isArray(stress) ||
    !stress.length ||
    !stress.every(scenario) ||
    !validLimits(limits)
  )
    return;
  const moving = Array.isArray(value.period_grid);
  const grid = moving ? value.period_grid : value.thresholds;
  if (
    !Array.isArray(grid) ||
    !grid.length ||
    !grid.every((row) =>
      moving
        ? object(row) &&
          Number.isSafeInteger(row.fast_period) &&
          Number.isSafeInteger(row.slow_period)
        : typeof row === 'string',
    )
  )
    return;
  return plan;
}

function ConfigEditor({ text, bars, update }: Props) {
  const { t } = useLocale();
  const dialog = useRef<HTMLDialogElement>(null);
  const editor = useRef<HTMLTextAreaElement>(null);
  const [draft, setDraft] = useState<string>();
  const parsed = draft === undefined ? undefined : checkDraft(draft, bars);
  return (
    <>
      <button
        className="json-action"
        type="button"
        onClick={() => {
          setDraft(text);
          dialog.current?.showModal();
          editor.current?.focus();
          editor.current?.setSelectionRange(0, 0);
          if (editor.current) editor.current.scrollTop = 0;
        }}
      >
        <span aria-hidden="true">{'{ }'}</span> JSON
      </button>
      <dialog
        className="config-dialog"
        ref={dialog}
        aria-label={t('Experiment configuration (JSON)')}
        onClose={() => setDraft(undefined)}
      >
        <div className="config-top">
          <h2>{t('Experiment configuration (JSON)')}</h2>
          <button
            type="button"
            disabled={!parsed}
            onClick={() => setDraft(JSON.stringify(parsed?.value, null, 2))}
          >
            {t('Format JSON')}
          </button>
        </div>
        <textarea
          aria-label={t('Experiment configuration (JSON)')}
          aria-invalid={draft !== undefined && !parsed}
          ref={editor}
          className="experiment-config"
          value={draft ?? text}
          onChange={(event) => setDraft(event.target.value)}
          spellCheck={false}
          autoCapitalize="off"
        />
        <div className="config-bottom">
          {parsed ? (
            <small>
              {parsed.replays} {t('Replays')} · {parsed.work}{' '}
              {t('Bars processed')}
            </small>
          ) : draft !== undefined ? (
            <span className="error" role="alert">
              {t('Check JSON syntax and required settings.')}
            </span>
          ) : null}
          <button type="button" onClick={() => dialog.current?.close()}>
            {t('Cancel')}
          </button>
          <button
            type="button"
            className="primary"
            disabled={!parsed}
            onClick={() => {
              if (parsed) {
                update(JSON.stringify(parsed.value, null, 2));
                dialog.current?.close();
              }
            }}
          >
            {t('Apply changes')}
          </button>
        </div>
      </dialog>
    </>
  );
}

export function ExecutionSummary(props: Props) {
  const { preview, update } = props;
  const { t, language } = useLocale();
  const [editing, setEditing] = useState(false);
  const limits = preview?.limits;
  const number = new Intl.NumberFormat(language, { useGrouping: true });
  function adjust(patch: Partial<typeof maximum>) {
    if (preview && limits)
      update(
        JSON.stringify(
          { ...preview.value, budget: { ...limits, ...patch } },
          null,
          2,
        ),
      );
  }
  const invalid = limits && !validLimits(limits);
  return (
    <section
      tabIndex={-1}
      id="workload"
      className="execution-summary"
      aria-label={t('Estimated workload')}
    >
      <div className="compute-header">
        <h2>{t('Estimated workload')}</h2>
        {limits && (
          <button
            type="button"
            disabled={editing && invalid}
            aria-expanded={editing}
            onClick={() => setEditing(!editing)}
          >
            {editing ? t('Done') : t('Edit limits')}
          </button>
        )}
        <ConfigEditor {...props} />
      </div>
      {limits && preview ? (
        <>
          <div className="workload">
            {metrics.map(([key, field, title, label]) => {
              const used = preview[field],
                limit = limits[key];
              const excess = used > limit;
              return (
                <div key={key} className={excess ? 'over-limit' : ''}>
                  <div className="usage">
                    <span>{t(title)}</span>
                    <strong>{number.format(used)}</strong>
                    <span>/</span>
                    {editing ? (
                      <input
                        aria-label={t(label)}
                        type="number"
                        min={1}
                        max={maximum[key]}
                        required
                        value={limit || ''}
                        onChange={(event) =>
                          adjust({ [key]: Number(event.target.value) })
                        }
                      />
                    ) : (
                      <span>{number.format(limit)}</span>
                    )}
                  </div>
                  <div className="quota" aria-hidden="true">
                    <i
                      style={{
                        width:
                          Math.min(100, (used / Math.max(1, limit)) * 100) +
                          '%',
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
          {invalid && (
            <div className="budget-warning" role="alert">
              {metrics
                .filter(
                  ([key]) =>
                    !Number.isSafeInteger(limits[key]) ||
                    limits[key] < 1 ||
                    limits[key] > maximum[key],
                )
                .map(([key, , , label]) => (
                  <span key={key}>
                    {t(label)} · 1 – {number.format(maximum[key])}
                  </span>
                ))}
            </div>
          )}
        </>
      ) : (
        <span role="alert">{t('Invalid configuration')}</span>
      )}
    </section>
  );
}

export function WorkloadBlocker({
  preview,
  update,
}: {
  preview: Estimate;
  update: Props['update'];
}) {
  const { t, language } = useLocale();
  const { limits } = preview;
  if (!limits) return null;
  const over = metrics.filter(([key, field]) => preview[field] > limits[key]);
  const canFit = over.every(([key, field]) => preview[field] <= maximum[key]);
  const format = new Intl.NumberFormat(language, { useGrouping: true });
  function target([key, field]: (typeof metrics)[number]) {
    return (
      format.format(preview[field]) +
      ' ' +
      t(key === 'max_bar_work' ? 'bars' : 'simulations')
    );
  }
  function raiseLimits() {
    const budget = { ...limits };
    for (const [key, field] of over) budget[key] = preview[field];
    update(JSON.stringify({ ...preview.value, budget }, null, 2));
  }
  return (
    <div className="workload-blocker">
      <div id="draft-blocker" role="alert">
        {over.map((metric) => (
          <p key={metric[0]}>
            {t('Required for this experiment')} {target(metric)} ·{' '}
            {t('Current limit')} {format.format(limits[metric[0]])}
          </p>
        ))}
        {!canFit && <p>{t('Reduce the workload')}</p>}
      </div>
      {canFit && (
        <button type="button" onClick={raiseLimits}>
          {t(over.length === 1 ? 'Raise limit to' : 'Raise limits to')}{' '}
          {over.map(target).join(' ' + t('and') + ' ')}
        </button>
      )}
    </div>
  );
}
