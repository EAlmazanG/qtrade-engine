import { useEffect, useState } from 'react';
import { useLocale } from './locale';
import {
  type Costs,
  type Market,
  type Profile,
  listProfiles,
  migrateProfiles,
  saveProfile,
  deleteProfile,
  validCosts,
} from './fee-profiles';

export function FeePicker({
  market,
  costs,
  apply,
  estimate = false,
  dataset = '',
  reference,
}: {
  market: Market;
  costs: object;
  apply: (value: Costs | null) => void;
  estimate?: boolean;
  dataset?: string;
  reference?: { reference_price: string; quantity: string };
}) {
  const { t } = useLocale();
  const [all, setAll] = useState<Profile[]>([]);
  const [chosen, setChosen] = useState('');
  const [name, setName] = useState('');
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [revision, reload] = useState(0);
  useEffect(() => {
    let live = true;
    async function load() {
      const migrated = await migrateProfiles();
      try {
        const items = await listProfiles(market);
        if (live) {
          setAll(items);
          setError(
            migrated
              ? ''
              : 'Some browser profiles could not be imported. Originals retained.',
          );
        }
      } catch {
        if (live) setError('Local fee profiles unavailable.');
      }
    }
    void load();
    return () => {
      live = false;
    };
  }, [market, revision]);
  const [role, setRole] = useState('');
  const published = all.filter((p) => p.source);
  const liquidity = (p: Profile) => p.name.split(' · ')[1];
  const roles = [
    ...new Set(
      published.map(liquidity).filter((r) => r === 'Maker' || r === 'Taker'),
    ),
  ];
  const rows = all.filter((p) => !p.source);
  const key = (p: Profile) => (p.source ? 'public:' : 'local:') + p.name;
  const selected = all.find((p) => key(p) === chosen);
  const active =
    selected &&
    Object.entries(selected.costs).every(
      ([k, v]) => Reflect.get(costs, k) === v,
    )
      ? selected
      : undefined;
  const origin =
    active &&
    validCosts(costs, market) &&
    Object.keys(costs).length ===
      Object.keys(active.costs).length + (active.source ? 2 : 0)
      ? {
          id: active.id,
          ...(active.source
            ? { spread_bps: costs.spread_bps, slippage_bps: costs.slippage_bps }
            : {}),
          ...reference,
        }
      : undefined;
  const estimating = estimate && 'commission_bps' in costs;
  const clean = name.trim();
  const duplicate = rows.find((p) => p.name === clean);
  async function persist(remove = false) {
    if (busy || !clean || (!remove && !validCosts(costs, market))) return;
    setBusy(true);
    try {
      if (remove && duplicate) {
        await deleteProfile(duplicate.id);
        setAll((old) => old.filter((p) => p.id !== duplicate.id));
        if (chosen === key(duplicate)) setChosen('');
      } else if (validCosts(costs, market)) {
        const saved = await saveProfile(market, clean, costs, duplicate?.id);
        setAll((old) => [...old.filter((p) => p.id !== duplicate?.id), saved]);
        setChosen(key(saved));
      }
      setName('');
      setEditing(false);
      setError('');
    } catch {
      setError(
        'Profile could not be saved or deleted. Reload profiles and try again.',
      );
    } finally {
      setBusy(false);
    }
  }
  function choose(id: string) {
    const profile = all.find((p) => key(p) === id);
    setChosen(id);
    setEditing(false);
    setName('');
    if (!profile) {
      if (estimate) apply(null);
      return;
    }
    apply({
      spread_bps: String(Reflect.get(costs, 'spread_bps') ?? '0'),
      slippage_bps: String(Reflect.get(costs, 'slippage_bps') ?? '0'),
      ...profile.costs,
    });
  }
  const options = (items: Profile[]) =>
    items.map((p) => (
      <option key={key(p)} value={key(p)}>
        {p.name}
      </option>
    ));
  return (
    <div className="fee-picker">
      {origin &&
        Object.entries(origin).map(([field, value]) => (
          <input
            key={field}
            type="hidden"
            name={'fee.' + dataset + '.' + field}
            value={value}
          />
        ))}
      <div className="fee-filters">
        {roles.length > 1 && (
          <label>
            {t('Filter by liquidity role')}
            <select
              value={role}
              onChange={(event) => setRole(event.target.value)}
            >
              <option value="">{t('All roles')}</option>
              {roles.map((r) => (
                <option key={r}>{r}</option>
              ))}
            </select>
          </label>
        )}
        <div className="fee-choices">
          <label>
            {t('Fee profile')}
            <select
              disabled={busy}
              aria-label={t('Fee profile')}
              value={active ? chosen : estimating ? 'adjusted' : ''}
              onChange={(e) => choose(e.target.value)}
            >
              <option value="">{t('Manual')}</option>
              {estimating && !active && (
                <option disabled value="adjusted">
                  {t('Modified profile')}
                </option>
              )}
              {rows.length > 0 && (
                <optgroup label={t('My profiles')}>{options(rows)}</optgroup>
              )}
              <optgroup
                label={t(
                  market === 'us'
                    ? 'US shares · monthly volume'
                    : 'Spot · 30-day USD volume',
                )}
              >
                {options(
                  published.filter(
                    (p) => !role || liquidity(p) === role || p === active,
                  ),
                )}
              </optgroup>
            </select>
          </label>
          {(!estimate || estimating) && (
            <button
              type="button"
              disabled={busy}
              aria-expanded={editing}
              onClick={() => {
                setName(active && !active.source ? active.name : '');
                setEditing(!editing);
              }}
            >
              {t(editing ? 'Cancel' : 'Save profile')}
            </button>
          )}
        </div>
      </div>
      {!estimate && 'spread_bps' in costs && 'slippage_bps' in costs && (
        <small className="fee-basis">
          {t('Spread')} {String(costs.spread_bps)} {t('bps')} ·{' '}
          {t('Slippage per side')} {String(costs.slippage_bps)} {t('bps')}
        </small>
      )}
      {active?.source && (
        <small>
          {t(
            market === 'us'
              ? 'US shares · monthly volume. Includes estimated SEC and TAF. Other fees excluded.'
              : 'Spot · 30-day USD volume. Both orders use the selected rate.',
          )}{' '}
          <a href={active.source} target="_blank" rel="noreferrer">
            {t('Fee schedule')} ↗
          </a>
        </small>
      )}
      {editing && (
        <div className="fee-choices">
          <label>
            {t('Platform and plan')}
            <input
              maxLength={64}
              placeholder={t('e.g. Broker · Standard')}
              value={name}
              onChange={(e) => setName(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  void persist();
                }
              }}
            />
          </label>
          <button
            type="button"
            disabled={busy || !clean || !validCosts(costs, market)}
            onClick={() => void persist()}
          >
            {t(duplicate ? 'Update profile' : 'Save locally')}
          </button>
          {duplicate && (
            <button
              type="button"
              onClick={() => {
                if (window.confirm(t('Delete this saved profile?')))
                  void persist(true);
              }}
            >
              {t('Delete profile')}
            </button>
          )}
          <small>
            {t('Saved in the local database and available to research agents.')}
          </small>
        </div>
      )}
      {error && (
        <small role="alert">
          {t(error)}{' '}
          <button
            type="button"
            onClick={() => {
              setEditing(false);
              setName('');
              reload((n) => n + 1);
            }}
          >
            {t('Reload profiles')}
          </button>
        </small>
      )}
    </div>
  );
}
