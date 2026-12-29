const isObject = (v) => v !== null && typeof v === 'object' && !Array.isArray(v)

/** `theirs` with what was edited between `base` and `mine`; lists count as one value. */
export function rebase(base, mine, theirs) {
  const out = { ...theirs }
  for (const [key, v] of Object.entries(mine)) {
    if (JSON.stringify(v) === JSON.stringify(base[key])) continue
    out[key] = [v, base[key], theirs[key]].every(isObject) ? rebase(base[key], v, theirs[key]) : v
  }
  return out
}
