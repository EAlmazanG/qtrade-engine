export type Provider = 'alpaca' | 'massive';
export type ConnectionStatus = Record<Provider, boolean>;
export const providers = [
  {
    id: 'alpaca',
    name: 'Alpaca Paper',
    pricing: 'https://docs.alpaca.markets/us/docs/about-market-data-api',
    plan: 'IEX Basic · Free / Algo Trader Plus · $99/month',
    description: 'IEX and historical SIP when permitted',
  },
  {
    id: 'massive',
    name: 'Massive Basic',
    pricing: 'https://massive.com/pricing?product=stocks',
    plan: 'Stocks Basic · Free',
    description: 'Optional historical SIP reference',
  },
] as const;

export function readStatus(value: unknown): ConnectionStatus {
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
