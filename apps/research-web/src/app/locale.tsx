'use client';
import {
  createContext,
  useContext,
  useEffect,
  useSyncExternalStore,
  type ReactNode,
} from 'react';
import messages from './es.json';

type Language = 'en' | 'es';
const dictionary = new Map(Object.entries(messages));
function spanish(value: string): string {
  const budget =
    /^Experiment exceeds its budget of replays or bars \((\d+), (\d+)\)$/.exec(
      value,
    );
  if (budget)
    return (
      dictionary.get('Budget exceeded') +
      ' · ' +
      budget[1] +
      ' ' +
      dictionary.get('Replays') +
      ' · ' +
      budget[2] +
      ' ' +
      dictionary.get('Bars processed')
    );
  const match = dictionary.get(value);
  if (match) return match;
  const parts = value.split(/( · | \(|\))/);
  return parts
    .map((part) => dictionary.get(part) ?? part)
    .join('')
    .replace(/\bbps\b/g, 'pb')
    .replace(/\bbars\b/g, 'velas')
    .replace(/\bdaily\b/g, 'diario')
    .replace('/share', '/acción')
    .replace('cap ', 'máx. ')
    .replace('fast period ', 'periodo rápido ')
    .replace('slow period ', 'periodo lento ')
    .replace('threshold ', 'umbral ');
}
function subscribe(notify: () => void) {
  window.addEventListener('qtrade-language', notify);
  return () => window.removeEventListener('qtrade-language', notify);
}
let preference: Language | undefined;
function readLanguage(): Language {
  if (preference) return preference;
  try {
    return localStorage.getItem('qtrade-language') === 'es' ? 'es' : 'en';
  } catch {
    return 'en';
  }
}
function change(next: Language) {
  preference = next;
  try {
    localStorage.setItem('qtrade-language', next);
  } catch {}
  window.dispatchEvent(new Event('qtrade-language'));
}
const Locale = createContext({
  language: 'en' as Language,
  t: (value: string) => value,
  change,
});
export function exactDecimal(value: string, language: Language) {
  return language === 'es' ? value.replace('.', ',') : value;
}

export function useLocale() {
  return useContext(Locale);
}
export function LocaleProvider({ children }: { children: ReactNode }) {
  const language = useSyncExternalStore(
    subscribe,
    readLanguage,
    () => 'en' as const,
  );
  useEffect(() => {
    document.documentElement.lang = language;
    window.dispatchEvent(new Event('qtrade-translated'));
  }, [language]);
  return (
    <Locale.Provider
      value={{
        language,
        change,
        t: language === 'es' ? spanish : (value) => value,
      }}
    >
      {children}
    </Locale.Provider>
  );
}
export function PageTitle({ name }: { name: string }) {
  const { t } = useLocale();
  useEffect(() => {
    document.title = t(name) + ' | qtrade-engine';
  }, [name, t]);
  return (
    <h1 id="workspace-title" tabIndex={-1}>
      {t(name)}
    </h1>
  );
}
