'use client';

import { useEffect, useState, type FormEvent } from 'react';

type Provider = 'alpaca' | 'massive';
type Connections = Record<Provider, boolean>;
type Evidence = { bundle: string; snapshot_id: string; observations: number };

const providers = [
  {
    id: 'alpaca',
    name: 'Alpaca Paper',
    description: 'IEX and historical SIP when permitted',
  },
  {
    id: 'massive',
    name: 'Massive Basic',
    description: 'Optional historical SIP reference',
  },
] as const;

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

function readStatus(value: unknown): Connections {
  if (
    !value ||
    typeof value !== 'object' ||
    !('alpaca' in value) ||
    typeof value.alpaca !== 'boolean' ||
    !('massive' in value) ||
    typeof value.massive !== 'boolean'
  )
    throw new Error('Invalid connection status');
  return { alpaca: value.alpaca, massive: value.massive };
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

function previousWeekdayInNewYork() {
  const fields = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/New_York',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(new Date());
  const date = ['year', 'month', 'day']
    .map((unit) => fields.find(({ type }) => type === unit)?.value)
    .join('-');
  const previous = new Date(date + 'T00:00:00Z');
  previous.setUTCDate(previous.getUTCDate() - 1);
  const weekday = previous.getUTCDay();
  if (weekday === 0 || weekday === 6)
    previous.setUTCDate(previous.getUTCDate() - (weekday === 0 ? 2 : 1));
  return previous.toISOString().slice(0, 10);
}

export function Connections() {
  const [connections, setConnections] = useState<Connections>();
  const [pending, setPending] = useState<Provider | 'history'>();
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [evidence, setEvidence] = useState<Evidence>();
  const [day, setDay] = useState('');
  const [feed, setFeed] = useState('iex');

  useEffect(() => {
    let current = true;
    void request('connections')
      .then((value) => {
        if (current) {
          setConnections(readStatus(value));
          setDay(previousWeekdayInNewYork());
        }
      })
      .catch((failure: unknown) => {
        if (current)
          setError(
            failure instanceof Error
              ? failure.message
              : 'Connection status unavailable',
          );
      });
    return () => {
      current = false;
    };
  }, []);

  async function act(action: Provider | 'history', task: () => Promise<void>) {
    setPending(action);
    setError('');
    setMessage('');
    try {
      await task();
    } catch (failure) {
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
      setConnections(readStatus(await request('connections')));
      setMessage('Credentials ready for this workspace session.');
    });
  }

  function remove(provider: Provider) {
    void act(provider, async () => {
      await request('connections/' + provider, 'DELETE');
      setConnections(readStatus(await request('connections')));
      if (provider === 'massive') {
        setFeed((current) => (current === 'massive' ? 'iex' : current));
      }
      setMessage('Credentials cleared.');
    });
  }

  function download(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const selection = String(form.get('feed'));
    const symbols = String(form.get('symbols'))
      .toUpperCase()
      .split(/[ ,]+/)
      .filter(Boolean);
    setEvidence(undefined);
    void act('history', async () => {
      const result = await request('history', 'POST', {
        day: form.get('day'),
        symbols,
        provider: selection === 'massive' ? 'massive' : 'alpaca',
        feed: selection === 'iex' ? 'iex' : 'sip',
      });
      setEvidence(readEvidence(result));
      setMessage('Session evidence is ready to download.');
    });
  }

  return (
    <div className="connections-grid">
      <div className="connection-list">
        {providers.map((provider) => (
          <section className="connection-card" key={provider.id}>
            <div className="connection-heading">
              <div>
                <h2>{provider.name}</h2>
                <p>{provider.description}</p>
              </div>
              <span
                className={
                  connections?.[provider.id]
                    ? 'connection-state active'
                    : 'connection-state'
                }
              >
                {connections?.[provider.id]
                  ? 'Saved for this session'
                  : connections
                    ? 'Not connected'
                    : 'Status unavailable'}
              </span>
            </div>
            <form
              onSubmit={(event) => save(event, provider.id)}
              autoComplete="off"
              method="post"
            >
              {provider.id === 'alpaca' ? (
                <>
                  <label>
                    Paper API key ID
                    <input
                      name="alpaca_key"
                      type="password"
                      autoComplete="new-password"
                      maxLength={1024}
                      required
                    />
                  </label>
                  <label>
                    Paper API secret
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
                  Massive API key
                  <input
                    name="massive_key"
                    type="password"
                    autoComplete="new-password"
                    maxLength={1024}
                    required
                  />
                </label>
              )}
              <div className="connection-actions">
                <button
                  className="primary"
                  disabled={!connections || pending !== undefined}
                  type="submit"
                >
                  {pending === provider.id
                    ? 'Updating…'
                    : connections?.[provider.id]
                      ? 'Replace credentials'
                      : 'Save credentials'}
                </button>
                {connections?.[provider.id] && (
                  <button
                    disabled={pending !== undefined}
                    type="button"
                    onClick={() => remove(provider.id)}
                  >
                    Clear
                  </button>
                )}
              </div>
            </form>
          </section>
        ))}
        <p className="connection-note">
          Credentials stay in the local capture service until cleared or the
          service restarts.
        </p>
      </div>
      <section className="connection-card download-card">
        <div className="connection-heading">
          <div>
            <h2>Download a session</h2>
            <p>Regular market hours, one-minute bars.</p>
          </div>
        </div>
        <form onSubmit={download}>
          <label>
            Exchange date (New York)
            <input
              name="day"
              type="date"
              value={day}
              onChange={(event) => setDay(event.target.value)}
              required
            />
          </label>
          <label>
            Symbols <span>Up to five, separated by commas.</span>
            <input
              name="symbols"
              defaultValue="AAPL, MSFT, VTI"
              maxLength={80}
              required
            />
          </label>
          <label>
            Feed
            <select
              name="feed"
              value={feed}
              onChange={(event) => setFeed(event.target.value)}
            >
              <option value="iex">Alpaca IEX</option>
              <option value="sip">Alpaca SIP</option>
              <option disabled={!connections?.massive} value="massive">
                Massive SIP
              </option>
            </select>
          </label>
          <button
            type="submit"
            className="primary"
            disabled={!connections?.alpaca || pending !== undefined}
          >
            {pending === 'history' ? 'Downloading…' : 'Download session'}
          </button>
        </form>
        {evidence && (
          <div className="evidence-result">
            <strong>{evidence.observations} minute bars</strong>
            <a href={`/api/local/history/${evidence.bundle}`}>
              Download Parquet and manifest
            </a>
            <code>{evidence.snapshot_id}</code>
          </div>
        )}
      </section>
      {message && (
        <p className="connection-feedback" role="status">
          {message}
        </p>
      )}
      {error && (
        <p className="error connection-feedback" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
