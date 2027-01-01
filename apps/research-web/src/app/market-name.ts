import names from '../../public/market-names.json';

const directory = new Map(Object.entries(names));
export const equities = [...directory.keys()].filter(
  (s) => !s.includes('/') && !s.startsWith('^'),
);
export const pairs = ['BTC/EUR', 'ETH/EUR', 'SOL/EUR'];

export function marketName(symbol: string) {
  return directory.get(symbol.trim().toUpperCase());
}

export function marketLabel(symbol = '') {
  const name = marketName(symbol);
  return name ? symbol + ' · ' + name : symbol;
}

function normalize(value: string) {
  return value
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .replace(/[^a-z0-9]/g, '');
}

export function marketMatch(symbol: string, query: string) {
  return matchesSearch(marketLabel(symbol), query);
}

export function matchesSearch(text: string, query: string) {
  const label = text.toLowerCase();
  return query
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .every((word) => {
      const token = normalize(word);
      return (
        label.includes(word) || (!!token && normalize(label).includes(token))
      );
    });
}

export function barInterval(minutes: number) {
  if (minutes === 1440) return '1d';
  return minutes % 60 === 0 ? minutes / 60 + 'h' : minutes + 'm';
}
