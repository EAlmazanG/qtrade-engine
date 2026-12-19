import { useLocale } from './locale';

export function CommissionModel({
  model,
  change,
  assessments = true,
}: {
  model: string;
  change: (model: string) => void;
  assessments?: boolean;
}) {
  const { t } = useLocale();
  return (
    <label>
      {t('Commission model')}
      <select
        aria-label={t('Commission model')}
        value={model}
        onChange={(event) => change(event.target.value)}
      >
        <option value="notional">{t('Percentage of notional')}</option>
        <option value="shares">{t('Per share with a cap')}</option>
        {assessments && (
          <option value="assessed">
            {t('Per share with sell assessments')}
          </option>
        )}
      </select>
    </label>
  );
}
