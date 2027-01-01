'use client';
import { HistorySearch } from '../visual';
import { Capabilities } from '../capabilities';
import { FeeOrigins } from '../fee-origins';
import { useStudyHistory } from './history';
import { schedulePoll } from '../poll';
import { PlanPicker, type DraftPlan } from './plan-picker';
import { Capacity } from './capacity';
import { PatternFees } from './pattern-fees';
import { selectedFee, feeMarket } from '../fee-profiles';
import { marketLabel } from '../market-name';
import { byCoverage, MarketSelector } from '../market-selector';
import { LinkedConditions, contextName } from './linked-conditions';
import { WorkspaceViews } from '../workspace-views';
import { useEffect, useState } from 'react';
import { PageTitle, useLocale } from '../locale';
import { type Dataset, marketCatalog, request } from '../research-contract';
import {
  toBasisPoints,
  costPercent,
  job,
  studyStatus,
  report,
  catalog,
  type Catalog,
  type ContextRule,
  baseUnit,
  resolution,
  checkSelection,
  settings,
  type Report,
  type Job,
} from './contract';
import { Picker, useLabel } from './picker';
import { RobustSetup, RobustResults } from './robust-view';
import { draft, prepare } from './robustness';
import { Results } from './results';

export default function Patterns() {
  const { t, language } = useLocale(),
    label = useLabel();
  const [advanced, setAdvanced] = useState(draft());
  const [library, setLibrary] = useState<Dataset[]>([]);
  const [events, setEvents] = useState<Catalog>({
    events: [],
    states: [],
    frames: {},
    nativeOnly: [],
    horizons: [],
  });

  const [asset, setAsset] = useState('');
  const [active, setActive] = useState<Job>();
  const [data, setData] = useState<Report>();
  const [links, setLinks] = useState<ContextRule[]>([]);
  const [selection, change] = useState<string[]>([]);
  const [plan, setPlan] = useState<DraftPlan>();
  const [planError, setPlanError] = useState('');
  const [parent, setParent] = useState<Job>();
  const [editing, setEditing] = useState(true);
  const [error, setError] = useState<'load' | 'action'>();
  const [loadAttempt, reload] = useState(0);
  const [reportAttempt, retryReport] = useState(0);
  const [sending, setSending] = useState(false);
  const [ready, setReady] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const busy = active?.status === 'running' || active?.status === 'queued';
  function open(study: Job, fromHistory = false) {
    setError(undefined);
    setData(undefined);
    setActive(study);
    if (fromHistory) window.history.pushState(null, '', '?study=' + study.id);
    else window.history.replaceState(null, '', '?study=' + study.id);
    setEditing(false);
    setExpanded(false);
  }
  function browse(show: boolean) {
    if (show === expanded) return;
    const url = new URL(window.location.href);
    if (show) url.searchParams.set('view', 'history');
    else url.searchParams.delete('view');
    window.history.pushState(null, '', url);
    setExpanded(show);
  }
  useEffect(() => {
    function restore() {
      const params = new URLSearchParams(location.search);
      setExpanded(params.get('view') === 'history');
      if (params.get('study') !== (active?.id ?? null)) {
        setActive(undefined);
        setData(undefined);
        setEditing(true);
        if (params.has('study')) reload((n) => n + 1);
      }
    }
    window.addEventListener('popstate', restore);
    return () => window.removeEventListener('popstate', restore);
  }, [active?.id]);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function load() {
      const [items, ids] = await Promise.all([
        marketCatalog(signal, true),
        request('patterns/catalog', { signal }).then(catalog),
      ]);
      const params = new URLSearchParams(window.location.search);
      const key = params.get('study');
      const pinned = params.get('dataset');
      if (!key && pinned) {
        if (!items.some((x) => x.id === pinned))
          throw new Error('Missing history');
        if (!signal.aborted) setAsset(pinned);
      }
      if (key && /^[a-f0-9]{64}$/.test(key)) {
        const item = job(await request('patterns/' + key, { signal }));
        if (item.id !== key) throw Error();
        if (!signal.aborted) {
          setActive(item);
          setEditing(false);
        }
      }
      if (!signal.aborted) {
        setExpanded(params.get('view') === 'history');
        setEvents(ids);
        setAdvanced(draft(undefined, ids.defaults));
        setLibrary(
          items.sort(
            (a, b) =>
              a.instrument.localeCompare(b.instrument) || byCoverage(a, b),
          ),
        );
        setReady(true);
      }
    }
    void load().catch(() => {
      if (!signal.aborted) setError('load');
    });
    return () => controller.abort();
  }, [loadAttempt]);
  const { history, historyFailed, retryHistory, more, loading, loadMore } =
    useStudyHistory(active);
  useEffect(() => {
    if (!active || (expanded && !busy)) return;
    const controller = new AbortController();
    const { signal } = controller;
    const path = 'patterns/' + active.id;
    async function readStudy() {
      try {
        if (busy) {
          const next = job(await request(path, { signal }));
          if (next.id !== active?.id) throw Error();
          if (!signal.aborted) setActive(next);
        } else if (active?.status === 'completed') {
          const view = settings(active).robustness ? '?summary=true' : '';
          const result = report(
            await request(path + '/report' + view, { signal }),
          );
          if (!signal.aborted) setData(result);
        }
      } catch {
        if (!signal.aborted) setError('load');
      }
    }
    if (busy) schedulePoll(signal, 900, readStudy);
    else void readStudy();
    return () => {
      controller.abort();
    };
  }, [active, busy, reportAttempt, expanded]);
  async function send(form?: FormData, action: 'cancel' | 'retry' = 'cancel') {
    if (form && !current) return;
    if (
      form &&
      (bps === null || invalidRates || !validCount || validation.issue)
    )
      return;
    if (form && combining && (issue || totalConditions < 2)) return;
    setPlanError('');
    setSending(true);
    setError(undefined);
    try {
      const profile = form && selectedFee(form);
      const common = !separate && extras.length > 0;
      const payload = form && {
        ...design,
        cost_bps: profile && !common ? undefined : bps,
        fee_profile: common ? undefined : profile,
        rate_reference: common ? profile : undefined,
        additional_costs: separate
          ? Object.fromEntries(
              extras.map((id) => [id, selectedFee(form, id) ?? rates[id]]),
            )
          : undefined,
      };
      const freeze = form && plan?.freeze;
      const result = form
        ? await request(freeze ? 'patterns/preregister' : 'patterns', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(freeze ? [payload] : payload),
          })
        : await request('patterns/' + active?.id + '/' + action, {
            method: 'POST',
          });
      open(job(freeze && Array.isArray(result) ? result[0] : result));
      window.scrollTo(0, 0);
    } catch (reason) {
      if (plan && reason instanceof Error) setPlanError(reason.message);
      else setError('action');
    } finally {
      setSending(false);
    }
  }
  const [combining, setCombining] = useState(false);
  function edit(names: string[], selectedAsset?: string, retry = false) {
    const reuse = retry || names.length > 0;
    window.history.replaceState(null, '', window.location.pathname);
    setParent(
      names.length && active?.status === 'completed' ? active : undefined,
    );
    setPlanError('');
    setPlan(
      reuse && !previous?.plan?.preregistration ? previous?.plan : undefined,
    );
    setLinks(reuse ? (previous?.contexts ?? []) : []);
    change(names.filter((n) => !n.includes('|')));
    setCombining(names.length > 0);
    setManualRevision((x) => x + 1);
    setCount(
      String(
        retry && previous
          ? previous.studies - (previous.plan?.preregistration ? 0 : 1)
          : names.length && previous
            ? previous.studies
            : 0,
      ),
    );
    const assetId = selectedAsset ?? active?.dataset_id ?? '';
    const saved = draft(
      reuse ? previous?.robustness : undefined,
      events.defaults,
    );
    if (selectedAsset && active && selectedAsset !== active.dataset_id)
      saved.additional = saved.additional.map((x) =>
        x === selectedAsset ? active.dataset_id : x,
      );
    const prices: Record<string, string> =
      active && previous
        ? {
            [active.dataset_id]: previous.cost,
            ...previous.additionalCosts,
          }
        : {};
    setCost(costPercent(prices[assetId] ?? previous?.cost ?? '', language));
    setIndividual(
      Boolean(previous?.additionalCosts && saved.additional.length),
    );
    setAmounts(
      Object.fromEntries(
        saved.additional.map((key) => [
          key,
          costPercent(prices[key] ?? '', language),
        ]),
      ),
    );
    setAdvanced(saved);

    setAsset(assetId);
    setEditing(true);
    setExpanded(false);
    window.scrollTo(0, 0);
  }
  const current = library.find((x) => x.id === asset) ?? library[0];
  const source = current?.source_format;
  const frames = events.frames[resolution(source)] ?? ['base'];
  const linked = combining && links.length > 0;
  const totalConditions = selection.length + (linked ? links.length : 0);
  const issue = !combining
    ? ''
    : !selection.length && linked
      ? 'Choose a first event.'
      : linked &&
          baseUnit(source) !== '1m' &&
          selection.some((key) => events.nativeOnly.includes(key.split('@')[0]))
        ? 'This event requires minute sessions'
        : links.some((r) => !library.some((x) => x.id === r.dataset_id))
          ? 'Missing history'
          : checkSelection(selection, events, frames);

  const validation = prepare(
    advanced,
    combining,
    library,
    current,
    frames.length,
    linked ? links.map((r) => r.dataset_id) : [],
  );
  const [manualRevision, setManualRevision] = useState(0);
  const [cost, setCost] = useState('');
  const [count, setCount] = useState('0');
  const minimum = parent ? settings(parent).studies : 0;
  const priorPlan = parent ? settings(parent).plan : undefined;
  const parentPlan = priorPlan?.preregistration ? undefined : priorPlan;
  const total = plan ? plan.budget : Number(count) + 1;
  const validCount = plan
    ? Boolean(
        plan.question.trim() &&
          Number.isSafeInteger(plan.external) &&
          plan.external >= (parentPlan ? 0 : minimum) &&
          Number.isSafeInteger(total) &&
          total > plan.external &&
          total <= 1000000,
      )
    : count !== '' &&
      Number.isInteger(total) &&
      total > minimum &&
      total <= 1000000;
  const design = current
    ? {
        dataset_id: current.id,
        robustness: advanced.enabled ? validation.options : undefined,
        studies: total,
        research_plan: plan && {
          question: plan.question,
          budget: plan.budget,
          external: plan.external,
        },
        contexts: linked ? links : undefined,
        combination: combining ? selection : [],
        parent_id: parent?.id,
      }
    : undefined;
  const preview = JSON.stringify(design);
  const bps = toBasisPoints(cost);
  const [individual, setIndividual] = useState(false);
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const extras = advanced.enabled ? advanced.additional : [];
  const separate = individual && extras.length > 0;
  const rates = Object.fromEntries(
    extras.map((id) => [id, toBasisPoints(amounts[id] ?? '')]),
  );
  const invalidRates = separate && Object.values(rates).includes(null);
  const [query, setQuery] = useState('');
  const unit = baseUnit(source);
  const horizons = !advanced.enabled
    ? events.horizons
    : validation.issue
      ? []
      : validation.options.horizons;
  const barUnit = {
    daily: ['daily bar', 'daily bars'],
    hourly: ['hourly bar', 'hourly bars'],
    minute: ['one-minute bar', 'one-minute bars'],
  }[resolution(source)][horizons.length === 1 && horizons[0] === 1 ? 0 : 1];
  const previous = active ? settings(active) : undefined;
  const pending = history.filter((s) =>
    ['queued', 'running'].includes(s.status),
  );
  const visible =
    !expanded || !query.trim()
      ? history
      : history.filter((s) => {
          const item = library.find((x) => x.id === s.dataset_id);
          const { names, contexts, plan: registered } = settings(s);
          return [
            registered?.question,
            marketLabel(item?.instrument),
            s.id,
            t(s.status),
            ...contexts.map((r) => label(contextName(r, library))),
            names.length ? label(names.join('+')) : t('Scan all patterns'),
          ]
            .join(' ')
            .toLowerCase()
            .includes(query.trim().toLowerCase());
        });
  return (
    <main className="research lab">
      <header className="research-header">
        <PageTitle name="Patterns" />
        <Capabilities />
      </header>
      <WorkspaceViews
        name={t('Patterns')}
        views={[
          {
            label:
              t('Study history') +
              (pending.length
                ? ' · ' + pending.length + ' ' + t('active')
                : ''),
            current: expanded,
            open: () => browse(true),
          },
          {
            label: t('+ New study'),
            current: editing && !expanded,
            open: () => (editing ? browse(false) : edit([])),
          },
          ...(!editing
            ? [
                {
                  label: t('Study details'),
                  current: !expanded,
                  open: () => browse(false),
                },
              ]
            : []),
        ]}
      />
      {historyFailed && (
        <p role="alert">
          {t('Study history could not be updated.')}{' '}
          <button type="button" onClick={retryHistory}>
            {t('Retry')}
          </button>
        </p>
      )}
      {error === 'action' && (
        <p role="alert">
          {t('Unable to confirm the action. Check study history.')}
        </p>
      )}
      {error === 'load' && (
        <p role="alert">
          {t('Study unavailable.')}{' '}
          <button
            type="button"
            onClick={() => {
              setError(undefined);
              if (ready) retryReport((n) => n + 1);
              else reload((n) => n + 1);
            }}
          >
            {t('Retry')}
          </button>
        </p>
      )}
      {!ready && !error && <p>{t('Loading…')}</p>}
      {ready &&
        editing &&
        (current ? (
          <form
            className="study-builder"
            hidden={expanded}
            onSubmit={(e) => {
              e.preventDefault();
              void send(new FormData(e.currentTarget));
            }}
          >
            <div>
              {parent && (
                <p>
                  {t('Based on')}{' '}
                  <a href={'?study=' + parent.id}>{parent.id.slice(0, 8)}</a>
                </p>
              )}
              <section>
                <h2>1 · {t('Which market?')}</h2>
                <MarketSelector
                  items={library}
                  selected={current}
                  disabled={sending}
                  change={(id) => {
                    if (id !== current.id) {
                      setCost('');
                      setAmounts({});
                      setIndividual(false);
                    }
                    setAsset(id);
                    setLinks([]);
                    window.history.replaceState(null, '', '?dataset=' + id);
                    setAdvanced({ ...advanced, additional: [] });
                  }}
                />
                {current.source_format?.startsWith('pattern-') && (
                  <small>
                    {t(
                      'Signal research only. Price returns exclude dividends. Gaps reset the indicators.',
                    )}
                  </small>
                )}
              </section>
              <Picker
                limit={4 - links.length}
                catalog={events}
                frames={frames}
                unit={unit}
                issue={issue}
                selection={selection}
                change={change}
                combine={combining}
                setCombine={(value) => {
                  setCombining(value);
                  if (!value) setLinks([]);
                }}
              />
              {combining && (selection.length > 0 || linked) && (
                <LinkedConditions
                  library={library}
                  current={current}
                  rules={links}
                  slots={4 - selection.length}
                  catalog={events}
                  change={(rules) => {
                    setLinks(rules);
                    if (rules.length)
                      setAdvanced({
                        ...advanced,
                        enabled: true,
                        additional: [],
                      });
                  }}
                />
              )}
              <section>
                <h2>3 · {t('What does each trade cost?')}</h2>
                {separate && <h3>{marketLabel(current.instrument)}</h3>}
                <div className="trade-cost-settings">
                  {feeMarket(current) && (
                    <div>
                      <PatternFees
                        key={current.id + manualRevision}
                        market={feeMarket(current)}
                        change={setCost}
                        sharedTargets={
                          !separate && extras.length
                            ? [current.id, ...advanced.additional].join(':')
                            : undefined
                        }
                      />
                    </div>
                  )}
                  <div>
                    <label>
                      {t('Total cost per trade (%)')}
                      <input
                        type="text"
                        inputMode="decimal"
                        id="study-cost"
                        name="cost"
                        required
                        value={cost}
                        onChange={(e) => {
                          setManualRevision((x) => x + 1);
                          setCost(e.target.value);
                        }}
                        placeholder={t('e.g. 0.30')}
                        aria-describedby="cost-tip"
                        aria-invalid={Boolean(cost) && bps === null}
                      />
                    </label>
                    <small id="cost-tip">
                      {t(
                        'Include fees, spread and slippage for both entry and exit.',
                      )}
                    </small>
                    {cost && bps === null ? (
                      <small role="alert">
                        {t(
                          'Enter a percentage from 0 to less than 100, with up to 6 decimals.',
                        )}
                      </small>
                    ) : (
                      bps !== null && (
                        <strong className="study-equivalent">
                          {costPercent(bps, language)} % ={' '}
                          {Number(bps).toLocaleString(language, {
                            maximumFractionDigits: 4,
                          })}{' '}
                          {t('bps')}
                        </strong>
                      )
                    )}
                  </div>
                </div>
              </section>
              <section>
                <h2>4 · {t('How do you want to count attempts?')}</h2>
                <PlanPicker
                  value={plan}
                  change={(next) => {
                    setPlanError('');
                    setPlan(next);
                  }}
                  parent={parentPlan}
                  minimum={minimum}
                >
                  <div>
                    <label>
                      {t('Previous attempts at this idea')}
                      <input
                        type="number"
                        name="studies"
                        required
                        min={minimum}
                        max="999999"
                        value={count}
                        onChange={(e) => setCount(e.target.value)}
                        aria-describedby="attempt-tip"
                      />
                    </label>
                    <small id="attempt-tip">
                      {minimum
                        ? t('Minimum from the previous study') + ' · ' + minimum
                        : t(
                            'First time? Leave 0. Count earlier variants, even discarded ones.',
                          )}
                    </small>
                    {validCount && (
                      <strong className="study-equivalent">
                        {t('Total including this study')} · {total}
                      </strong>
                    )}
                  </div>
                </PlanPicker>
                <details className="study-list">
                  <summary>{t('Why count attempts?')}</summary>
                  <p>
                    {t(
                      'One full scan counts as one attempt. Include related tests outside this app. More attempts require stronger evidence to rule out chance.',
                    )}
                  </p>
                </details>
              </section>
              <RobustSetup
                linked={linked}
                value={advanced}
                change={setAdvanced}
                library={library}
                current={current}
                combo={combining}
                work={validation.work}
                issue={validation.issue}
              />
              {extras.length > 0 && (
                <section>
                  <label className="rb-check">
                    <input
                      type="checkbox"
                      checked={individual}
                      onChange={(event) => setIndividual(event.target.checked)}
                    />
                    {t('Set costs per asset')}
                  </label>
                  {separate ? (
                    extras.map((id) => {
                      const target = library.find((item) => item.id === id);
                      return (
                        target && (
                          <AssetCost
                            key={id}
                            target={target}
                            value={amounts[id] ?? ''}
                            change={(value) =>
                              setAmounts((prev) => ({ ...prev, [id]: value }))
                            }
                          />
                        )
                      );
                    })
                  ) : (
                    <small>{t('All assets use the same percentage.')}</small>
                  )}
                </section>
              )}
              {design &&
                validCount &&
                !validation.issue &&
                !issue &&
                (!combining || totalConditions >= 2) && (
                  <Capacity key={preview} body={preview} unit={unit} />
                )}
            </div>
            <aside className="study-preview" aria-labelledby="preview-title">
              <h2 id="preview-title">{t('What will be tested?')}</h2>
              <strong>
                {marketLabel(current.instrument)} · {unit}
              </strong>
              <small>
                {current.first_opened_at.slice(0, 10)} –{' '}
                {current.last_closed_at.slice(0, 10)}
              </small>
              <small>
                {current.candle_count.toLocaleString(language)} {t('bars')}
              </small>
              <hr />
              {!combining ? (
                <strong>
                  {events.events.length} {t('patterns tested separately')}
                </strong>
              ) : (
                <>
                  <strong>
                    {t(
                      totalConditions < 2
                        ? totalConditions === 0
                          ? 'Choose a first event.'
                          : 'Add one more condition.'
                        : 'All conditions must hold',
                    )}
                  </strong>
                  {totalConditions > 0 && (
                    <ol>
                      {selection.map((k, i) => (
                        <li key={i}>{label(k, unit)}</li>
                      ))}
                      {links.map((r) => (
                        <li key={r.dataset_id}>
                          {label(contextName(r, library))} ·{' '}
                          {r.max_age_minutes || 0} min
                        </li>
                      ))}
                    </ol>
                  )}
                </>
              )}
              {(!combining || totalConditions >= 2) && (
                <p>
                  {t(
                    combining
                      ? 'Compare the combined signal with its individual conditions and similar periods without signals.'
                      : 'Compare net returns after each signal with similar periods without it.',
                  )}
                </p>
              )}
              {linked && (
                <small>
                  {t('Context')} × {links.length}
                </small>
              )}
              {advanced.enabled && (
                <small>
                  {t('Robustness')} · {advanced.additional.length + 1} ×{' '}
                  {t('Asset')}
                  {validation.options.auto_pairs &&
                    !combining &&
                    ' · ' + t('Automatic pairs')}
                </small>
              )}
              <hr />
              <strong>{t('Simulated entry')}</strong>
              <p>{t('At the next open after the signal.')}</p>
              <strong>{t('Return measured after entry')}</strong>
              <p>
                {horizons.length ? (
                  <>
                    {new Intl.ListFormat(language).format(horizons.map(String))}{' '}
                    {t(barUnit)}
                  </>
                ) : (
                  t('Check validation settings.')
                )}
              </p>
              <hr />
              {bps !== null && (
                <p>
                  {t(separate ? 'Base asset cost' : 'Total cost per trade')} ·{' '}
                  <strong>{costPercent(bps, language)} %</strong>
                </p>
              )}
              {(!validCount || invalidRates) && (
                <p className="field-error">
                  {t(
                    !validCount
                      ? 'Check previous attempts and the research plan.'
                      : 'Check the costs for each asset.',
                  )}
                </p>
              )}
              {bps === null && (
                <button
                  className="cost-required"
                  type="button"
                  onClick={() => document.getElementById('study-cost')?.focus()}
                >
                  {t('Enter total cost')}
                </button>
              )}
              {planError && <p role="alert">{t(planError)}</p>}
              <button
                className="primary"
                type="submit"
                disabled={
                  sending ||
                  !current ||
                  Boolean(validation.issue) ||
                  invalidRates ||
                  !validCount ||
                  bps === null ||
                  (combining && (Boolean(issue) || totalConditions < 2))
                }
              >
                {t(
                  sending
                    ? 'Sending…'
                    : plan?.freeze
                      ? 'Lock and analyze'
                      : 'Analyze patterns',
                )}
              </button>
            </aside>
          </form>
        ) : (
          !expanded && <a href="/assets">{t('Add history')}</a>
        ))}
      {!expanded && (
        <>
          {!editing && previous && (
            <small>
              {previous.plan?.preregistration &&
                t('Locked design') +
                  ' · ' +
                  previous.plan.preregistration.slice(0, 8) +
                  ' · '}
              {previous.plan
                ? previous.plan.question +
                  ' · ' +
                  t('Attempt limit') +
                  ' ' +
                  previous.plan.budget
                : t('Exploratory study')}
            </small>
          )}
          {!editing && active?.status === 'completed' && !data && !error && (
            <p role="status">{t('Loading…')}</p>
          )}
          {!editing && active && active.status !== 'completed' && (
            <section
              className="study-progress"
              aria-label={t('Analysis status')}
            >
              <strong role="status">{studyStatus(active, t)}</strong>
              <h2>
                {marketLabel(
                  library.find((x) => x.id === active.dataset_id)?.instrument,
                ) || active.dataset_id.slice(0, 8)}
              </h2>
              <p>
                {previous?.names.length
                  ? label(
                      [
                        ...previous.names,
                        ...previous.contexts.map((r) =>
                          contextName(r, library),
                        ),
                      ].join('+'),
                    )
                  : t('Scan all patterns')}
              </p>
              <div className="report-actions">
                {busy ? (
                  <button disabled={sending} onClick={() => void send()}>
                    {t('Cancel')}
                  </button>
                ) : (
                  <>
                    <button
                      type="button"
                      disabled={sending}
                      onClick={() => void send(undefined, 'retry')}
                    >
                      {t('Retry study')}
                    </button>
                    <button
                      onClick={() =>
                        edit(previous?.names ?? [], undefined, true)
                      }
                    >
                      {t('Review settings')}
                    </button>
                  </>
                )}
              </div>
            </section>
          )}
          {!editing && active && data && (
            <FeeOrigins
              key={'fees-' + active.id}
              kind="patterns"
              id={active.id}
            />
          )}
          {!editing && previous?.parent && (
            <p>
              {t('Based on')}{' '}
              <a href={'?study=' + previous.parent}>
                {previous.parent.slice(0, 8)}
              </a>
            </p>
          )}
          {!editing &&
            active &&
            data &&
            (data.assets && data.config.robustness ? (
              <RobustResults
                key={active.id}
                report={data}
                assets={data.assets}
                options={data.config.robustness}
                id={active.id}
                reuse={edit}
              />
            ) : (
              <Results
                key={active.id}
                data={data}
                datasetId={active.dataset_id}
                id={active.id}
                reuse={edit}
              />
            ))}
        </>
      )}
      {expanded && (
        <section className="lab-history">
          <div className="run-library-heading">
            <h2>{t('Studies')}</h2>
            {history.length > 0 && (
              <HistorySearch
                label="Search studies"
                hint="Symbol, pattern or ID"
                value={query}
                change={setQuery}
                count={visible.length}
                total={history.length}
              />
            )}
          </div>
          {!historyFailed && !visible.length && (
            <p>
              {t(
                history.length
                  ? 'No matching studies.'
                  : 'No studies to display.',
              )}
            </p>
          )}
          {visible.map((s) => {
            const config = settings(s);
            const series = library.find((x) => x.id === s.dataset_id);
            return (
              <button
                key={s.id}
                aria-pressed={!editing && active?.id === s.id}
                disabled={sending}
                onClick={() => {
                  open(s, true);
                  window.scrollTo(0, 0);
                }}
              >
                <strong>
                  {marketLabel(series?.instrument ?? s.dataset_id.slice(0, 8))}
                  <small>
                    {series &&
                      (series.timeframe ?? baseUnit(series.source_format)) +
                        ' · '}
                    {s.dataset_id.slice(0, 8)}
                  </small>
                </strong>
                <span>
                  {config.names.length
                    ? label(
                        config.names.join('+'),
                        baseUnit(
                          library.find((x) => x.id === s.dataset_id)
                            ?.source_format,
                        ),
                      )
                    : t('Scan all patterns')}
                  <small>
                    {config.contexts.map(
                      (r) => label(contextName(r, library)) + ' · ',
                    )}
                    {config.robustness && t('Robustness') + ' · '}
                    {config.additionalCosts
                      ? t('Costs per asset')
                      : costPercent(config.cost, language) + ' %'}{' '}
                    ·{' '}
                    {config.plan?.preregistration &&
                      t('Locked design') +
                        ' · ' +
                        config.plan.preregistration.slice(0, 8) +
                        ' · '}
                    {config.plan
                      ? config.plan.question + ' · ' + t('Attempt limit')
                      : t('Total attempts')}{' '}
                    {config.studies} · {s.id.slice(0, 8)}
                  </small>
                </span>
                <time>{s.created_at.slice(0, 16).replace('T', ' ')} UTC</time>
                <span className={s.status}>{t(s.status)}</span>
              </button>
            );
          })}
          {expanded && more && (
            <button disabled={loading} onClick={loadMore}>
              {t(loading ? 'Loading…' : 'Load more')}
            </button>
          )}
        </section>
      )}
    </main>
  );
}

function AssetCost({
  target,
  value,
  change,
}: {
  target: Dataset;
  value: string;
  change: (value: string) => void;
}) {
  const { t } = useLocale();
  const [revision, reset] = useState(0);
  const invalid = Boolean(value) && toBasisPoints(value) === null;
  return (
    <div>
      <h3>{marketLabel(target.instrument)}</h3>
      <PatternFees
        key={revision}
        market={feeMarket(target)}
        dataset={target.id}
        change={change}
      />
      <div className="study-costs">
        <label>
          {t('Total cost per trade (%)')} · {target.instrument}
          <input
            required
            inputMode="decimal"
            value={value}
            aria-invalid={invalid}
            onChange={(event) => {
              reset((x) => x + 1);
              change(event.target.value);
            }}
          />
        </label>
        {invalid && (
          <small role="alert">
            {t(
              'Enter a percentage from 0 to less than 100, with up to 6 decimals.',
            )}
          </small>
        )}
      </div>
    </div>
  );
}
