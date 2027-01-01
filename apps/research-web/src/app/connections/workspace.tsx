'use client';

import { marketLabel } from '../market-name';
import { useLocale } from '../locale';
import { useEffect, useState, type FormEvent } from 'react';

import {
  providers,
  readStatus,
  type ConnectionStatus,
  type Provider,
} from './providers';
type Evidence = { bundle: string; snapshot_id: string; observations: number };

async function request(
  path: string,
  method = 'GET',
  body?: object,
): Promise<unknown> {
  const response = await fetch('/api/local/' + path, {
    method,
    cache: 'no-store',
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(path === 'history' ? 70_000 : 6000),
  });
  const result: unknown =
    response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    if (result && typeof result === 'object') {
      if ('detail' in result && typeof result.detail === 'string')
        throw new Error(result.detail);
      if ('error' in result && typeof result.error === 'string')
        throw new Error(result.error);
    }
    throw new Error('The market data request failed');
  }
  return result;
}

function readEvidence(value: unknown): Evidence {
  if (
    !value ||
    typeof value !== 'object' ||
    !('bundle' in value) ||
    typeof value.bundle !== 'string' ||
    !/^[a-f0-9]{32}$/.test(value.bundle) ||
    !('snapshot_id' in value) ||
    typeof value.snapshot_id !== 'string' ||
    !/^[a-f0-9]{64}$/.test(value.snapshot_id) ||
    !('observations' in value) ||
    typeof value.observations !== 'number'
  )
    throw new Error('Invalid download result');
  return {
    bundle: value.bundle,
    snapshot_id: value.snapshot_id,
    observations: value.observations,
  };
}

function todayInNewYork() {
  const fields = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/New_York',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date());
  const date = ['year', 'month', 'day']
    .map((unit) => fields.find(({ type }) => type === unit)?.value)
    .join('-');
  return date;
}

function previousWeekdayInNewYork() {
  const previous = new Date(todayInNewYork() + 'T00:00:00Z');
  previous.setUTCDate(previous.getUTCDate() - 1);
  const weekday = previous.getUTCDay();
  if (weekday === 0 || weekday === 6)
    previous.setUTCDate(previous.getUTCDate() - (weekday === 0 ? 2 : 1));
  return previous.toISOString().slice(0, 10);
}

export function Connections() {
  const { t } = useLocale();
  const [editing, setEditing] = useState<Provider>();
  const [attempt, setAttempt] = useState(0);
  const [connections, setConnections] = useState<ConnectionStatus>();
  const [pending, setPending] = useState<Provider | 'history'>();
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [evidence, setEvidence] = useState<Evidence>();
  const [day, setDay] = useState('');
  const [feed, setFeed] = useState('iex');
  const [symbolsText, setSymbolsText] = useState('AAPL, MSFT, VTI');

  const symbols = Array.from(
    new Set(
      symbolsText
        .toUpperCase()
        .split(/[\s,]+/)
        .filter(Boolean),
    ),
  );
  const invalidSymbol = symbols.some(
    (symbol) => !/^[A-Z][A-Z0-9.-]{0,14}$/.test(symbol),
  );
  const weekend =
    day && [0, 6].includes(new Date(day + 'T00:00:00Z').getUTCDay());
  const issue = weekend
    ? 'Choose a weekday.'
    : symbols.length > 5
      ? 'Choose up to five symbols.'
      : invalidSymbol
        ? 'Check the symbol format.'
        : '';
  const locked = pending !== undefined;

  useEffect(() => {
    let current = true;
    void request('connections')
      .then((value) => {
        if (current) {
          const status = readStatus(value);
          setConnections(status);
          if (!status.massive)
            setFeed((feed) => (feed === 'massive' ? 'iex' : feed));
          setDay((current) => current || previousWeekdayInNewYork());
        }
      })
      .catch(() => {
        if (current) setError('Cannot reach the local market data service.');
      });
    return () => {
      current = false;
    };
  }, [attempt]);

  async function act(action: Provider | 'history', task: () => Promise<void>) {
    setPending(action);
    setEvidence(undefined);
    setError('');
    setMessage('');
    try {
      await task();
    } catch (failure) {
      if (action !== 'history') {
        setConnections(undefined);
        setEditing(undefined);
        setError(
          'Could not confirm credential status. Check again before making changes.',
        );
        return;
      }
      setError(
        failure instanceof Error
          ? failure.message
          : 'The request could not be completed',
      );
    } finally {
      setPending(undefined);
    }
  }

  function save(event: FormEvent<HTMLFormElement>, provider: Provider) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form));
    form.reset();
    void act(provider, async () => {
      await request('connections/' + provider, 'PUT', values);
      const status = readStatus(await request('connections'));
      setConnections(status);
      if (!status[provider]) throw Error();
      setEditing(undefined);
      setMessage('Credentials ready for this workspace session.');
    });
  }

  function remove(provider: Provider) {
    void act(provider, async () => {
      await request('connections/' + provider, 'DELETE');
      const status = readStatus(await request('connections'));
      setConnections(status);
      if (status[provider]) throw Error();
      setEditing(undefined);
      if (provider === 'massive') {
        setFeed((current) => (current === 'massive' ? 'iex' : current));
      }
      setMessage('Credentials cleared.');
    });
  }

  function download(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!connections?.alpaca || locked || issue || !symbols.length || !day)
      return;
    void act('history', async () => {
      const result = await request('history', 'POST', {
        day,
        symbols,
        provider: feed === 'massive' ? 'massive' : 'alpaca',
        feed: feed === 'iex' ? 'iex' : 'sip',
      });
      setEvidence(readEvidence(result));
    });
  }

  const retention = (
    <p className="connection-note">
      {t(
        'Credentials stay in the local capture service until cleared or the service restarts.',
      )}{' '}
    </p>
  );
  return (
    <div className="connections-grid">
      <div className="connection-list">
        <div className="provider-title">
          <h2>{t('Market data providers')}</h2>
          {connections && (
            <small>
              {Object.values(connections).filter(Boolean).length} /{' '}
              {providers.length} {t('with credentials')}
            </small>
          )}
        </div>
        {!connections && error && (
          <div className="connection-retry">
            <span className="error" role="alert">
              {t(error)}
            </span>
            <button
              type="button"
              onClick={() => {
                setError('');
                setAttempt((n) => n + 1);
              }}
            >
              {t('Retry')}
            </button>
          </div>
        )}
        {providers.map((provider) => (
          <section className="connection-card" key={provider.id}>
            <div className="connection-heading">
              <span
                aria-hidden="true"
                className={'provider-mark ' + provider.id}
              >
                {provider.name[0]}
              </span>
              <div>
                <h3>{provider.name}</h3>
                <p>{t(provider.description)}</p>
              </div>
              <span
                className={
                  connections?.[provider.id]
                    ? 'connection-state active'
                    : 'connection-state'
                }
              >
                {connections?.[provider.id]
                  ? t('Saved for this session')
                  : connections
                    ? t('No credentials')
                    : error
                      ? t('Status unavailable')
                      : t('Checking…')}
              </span>
              <button
                type="button"
                disabled={!connections || locked}
                aria-label={
                  (editing === provider.id
                    ? t('Cancel')
                    : connections?.[provider.id]
                      ? t('Manage')
                      : t('Connect')) +
                  ' ' +
                  provider.name
                }
                aria-expanded={editing === provider.id}
                onClick={() =>
                  setEditing(editing === provider.id ? undefined : provider.id)
                }
              >
                {editing === provider.id
                  ? t('Cancel')
                  : connections?.[provider.id]
                    ? t('Manage')
                    : t('Connect')}
              </button>
            </div>
            {editing === provider.id && (
              <form
                onSubmit={(event) => save(event, provider.id)}
                autoComplete="off"
                method="post"
              >
                {provider.id === 'alpaca' ? (
                  <>
                    <label>
                      {t('Paper API key ID')}{' '}
                      <input
                        name="alpaca_key"
                        type="password"
                        autoComplete="new-password"
                        maxLength={1024}
                        required
                      />
                    </label>
                    <label>
                      {t('Paper API secret')}{' '}
                      <input
                        name="alpaca_secret"
                        type="password"
                        autoComplete="new-password"
                        maxLength={1024}
                        required
                      />
                    </label>
                  </>
                ) : (
                  <label>
                    {t('Massive API key')}{' '}
                    <input
                      name="massive_key"
                      type="password"
                      autoComplete="new-password"
                      maxLength={1024}
                      required
                    />
                  </label>
                )}
                {retention}
                <div className="connection-actions">
                  <button
                    className="primary"
                    disabled={!connections || pending !== undefined}
                    type="submit"
                  >
                    {pending === provider.id
                      ? t('Updating…')
                      : connections?.[provider.id]
                        ? t('Replace credentials')
                        : t('Save credentials')}
                  </button>
                  {connections?.[provider.id] && (
                    <button
                      disabled={pending !== undefined}
                      type="button"
                      onClick={() => remove(provider.id)}
                    >
                      {t('Clear')}{' '}
                    </button>
                  )}
                </div>
              </form>
            )}
          </section>
        ))}
        {message && (
          <p className="connection-feedback" role="status">
            {t(message)}
          </p>
        )}
        {!editing && retention}
      </div>
      <section
        className="connection-card session-export"
        aria-labelledby="export-heading"
      >
        <div className="export-heading">
          <svg
            width="22"
            height="22"
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5" />
          </svg>
          <div>
            <h2 id="export-heading">{t('Export one trading day')}</h2>
            <p>
              {t(
                'US equities · One-minute bars · ZIP with Parquet and manifest',
              )}
            </p>
          </div>
          {connections && !connections.alpaca && (
            <small className="export-requirement">
              {t('Requires Alpaca Paper')}
            </small>
          )}
        </div>
        {connections?.alpaca && (
          <form
            onSubmit={download}
            onChange={() => {
              setEvidence(undefined);
              setError('');
            }}
          >
            <label>
              {t('Exchange date (New York)')}
              <input
                name="day"
                type="date"
                value={day}
                max={todayInNewYork()}
                disabled={locked}
                onChange={(event) => setDay(event.target.value)}
                required
              />
            </label>
            <label>
              {t('Feed')}
              <select
                name="feed"
                disabled={locked}
                value={feed}
                onChange={(event) => setFeed(event.target.value)}
              >
                <option value="iex">Alpaca IEX</option>
                <option value="sip">Alpaca SIP</option>
                <option disabled={!connections.massive} value="massive">
                  Massive SIP
                </option>
              </select>
            </label>
            <label className="export-symbols">
              <span>
                {t('Symbols')}
                <small aria-hidden="true">{symbols.length} / 5</small>
              </span>
              <input
                name="symbols"
                aria-label={t('Symbols')}
                value={symbolsText}
                onChange={(event) => setSymbolsText(event.target.value)}
                maxLength={80}
                placeholder="AAPL, MSFT, VTI"
                autoComplete="off"
                disabled={locked}
                required
              />
              {symbols.length > 0 && !issue && (
                <small aria-hidden="true">
                  {symbols.map(marketLabel).join(', ')}
                </small>
              )}
            </label>
            <div className="export-action" aria-live="polite">
              {evidence ? (
                <>
                  <span title={evidence.snapshot_id}>
                    {evidence.observations.toLocaleString()} {t('minute bars')}{' '}
                    · {symbols.map(marketLabel).join(', ')}
                  </span>
                  <a download href={'/api/local/history/' + evidence.bundle}>
                    ↓ {t('Download ZIP')}
                  </a>
                </>
              ) : (
                <>
                  <span className={issue ? 'loss' : ''}>
                    {issue ? t(issue) : t('Regular trading hours')}
                  </span>
                  <button
                    type="submit"
                    className="primary"
                    disabled={locked || !!issue || !symbols.length || !day}
                  >
                    {pending === 'history'
                      ? t('Preparing ZIP…')
                      : t('Prepare ZIP')}
                  </button>
                </>
              )}
            </div>
          </form>
        )}
      </section>
      {connections && error && (
        <p className="error connection-feedback" role="alert">
          {t(error)}
        </p>
      )}
    </div>
  );
}
