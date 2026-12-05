// UI metadata for the built-in "markets" mod (format: see the end of lib/meta.js)
import { ChartCandlestick } from '@lucide/svelte'

export default {
  cat: 'Finance & energy',
  services: {
    markets: { label: 'Stocks & crypto', icon: ChartCandlestick, desc: 'Prices, daily change and sparkline from CoinGecko or Yahoo Finance, no API key' },
  },
  fields: {
    source: ['Source', 'Fetching', 'crypto: CoinGecko ids such as bitcoin, stock: Yahoo symbols such as AAPL or ^GDAXI'],
    symbols: ['Symbols', 'Fetching', 'Comma-separated, see the help above'],
    currency: ['Currency', 'Fetching', 'Crypto only, e.g. eur or usd; stocks use the currency of their exchange'],
  },
}
