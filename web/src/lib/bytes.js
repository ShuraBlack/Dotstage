import { lang } from './i18n.js'

/** 1536 -> "1.5 KB" (German: "1,5 KB"); binary steps, like file managers. */
export function fmtBytes(n) {
  if (n == null) return '–'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let i = 0
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++ }
  return `${n.toLocaleString(lang, { maximumFractionDigits: n < 10 && i ? 1 : 0 })} ${units[i]}`
}
