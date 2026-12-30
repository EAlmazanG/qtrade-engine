import { useEffect, useState, type ReactNode } from 'react';
import { useLocale } from '../locale';
import { request } from '../research-contract';
import { obj, isPlan, type ResearchPlan } from './contract';

type Saved = ResearchPlan & { local: number; remaining: number };
export type DraftPlan = ResearchPlan & { creating?: boolean; freeze?: boolean };

function saved(v: unknown): v is Saved {
  return (
    obj(v) &&
    Number.isSafeInteger(v.local) &&
    Number.isSafeInteger(v.remaining) &&
    isPlan(v)
  );
}

export function PlanPicker({
  value,
  change,
  parent,
  minimum,
  children,
}: {
  value?: DraftPlan;
  change: (v?: DraftPlan) => void;
  parent?: ResearchPlan;
  minimum: number;
  children: ReactNode;
}) {
  const { t } = useLocale();
  const [plans, setPlans] = useState<Saved[]>([]);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    async function refresh() {
      try {
        const result = await request('patterns/plans', { signal });
        if (!Array.isArray(result) || !result.every(saved)) throw Error();
        if (!signal.aborted) {
          setPlans(result);
          setFailed(false);
        }
      } catch {
        if (!signal.aborted) setFailed(true);
      }
    }
    void refresh();
    window.addEventListener('focus', refresh);
    return () => {
      controller.abort();
      window.removeEventListener('focus', refresh);
    };
  }, []);
  const current = plans.find((x) => x.question === value?.question);
  return (
    <div className="study-plan">
      <label>
        {t('Research plan')}
        <select
          disabled={!!parent}
          value={
            value?.freeze
              ? 'freeze'
              : value?.creating
                ? 'new'
                : value
                  ? 'plan:' + value.question
                  : ''
          }
          onChange={(e) => {
            const id = e.target.value;
            change(
              id === 'freeze'
                ? {
                    question: '',
                    budget: minimum + 1,
                    external: minimum,
                    creating: true,
                    freeze: true,
                  }
                : id === 'new'
                  ? {
                      question: '',
                      budget: 0,
                      external: minimum,
                      creating: true,
                    }
                  : plans.find((x) => 'plan:' + x.question === id),
            );
          }}
        >
          <option value="">{t('Exploratory study')}</option>
          <option value="freeze">{t('Lock this design before running')}</option>
          <option value="new">{t('New research plan')}</option>
          {value && !value.creating && !current && (
            <option value={'plan:' + value.question}>{value.question}</option>
          )}
          {plans.map((x) => (
            <option
              key={x.question}
              disabled={
                !!x.preregistration || (!parent && x.external < minimum)
              }
              value={'plan:' + x.question}
            >
              {x.question}
            </option>
          ))}
        </select>
      </label>
      {failed && <small>{t('Could not load research plans.')}</small>}
      {!value ? (
        children
      ) : value.creating ? (
        <>
          <label>
            {t('Research question')}
            <input
              type="text"
              required
              maxLength={160}
              value={value.question}
              onChange={(e) => change({ ...value, question: e.target.value })}
            />
          </label>
          {!value.freeze && (
            <label>
              {t('Attempt limit')}
              <input
                type="number"
                required
                min={value.external + 1}
                max={1000000}
                value={value.budget || ''}
                onChange={(e) =>
                  change({ ...value, budget: Number(e.target.value) })
                }
              />
            </label>
          )}
          <label>
            {t('Attempts outside this plan')}
            <input
              type="number"
              required
              min={minimum}
              max={999999}
              value={value.external}
              onChange={(e) =>
                change({
                  ...value,
                  external: Number(e.target.value),
                  budget: value.freeze
                    ? Number(e.target.value) + 1
                    : value.budget,
                })
              }
            />
          </label>
          <small>
            {t(
              value.freeze
                ? 'One fixed study plus prior attempts. Further changes count as new research.'
                : 'Include prior attempts in the limit. The first study locks both counts.',
            )}
          </small>
        </>
      ) : (
        current && (
          <>
            <strong>
              {current.remaining} {t('remaining')} · {current.budget}{' '}
              {t('total')}
            </strong>
            <small>
              {current.local} {t('registered')} · {current.external}{' '}
              {t('external attempts')}
            </small>
            {!current.remaining && (
              <small>
                {t(
                  'Research budget exhausted. Only identical retries are allowed.',
                )}
              </small>
            )}
          </>
        )
      )}
    </div>
  );
}
