/** Call in an $effect: runs fn every ms while the tab is visible, and right away when it becomes visible
 *  again. Errors are skipped: they happen while Dotstage restarts. */
export function poll(fn, ms) {
  const run = async () => {
    if (document.hidden) return
    try {
      await fn()
    } catch {
      /* the next one catches up */
    }
  }
  const timer = setInterval(run, ms)
  document.addEventListener('visibilitychange', run)
  return () => {
    clearInterval(timer)
    document.removeEventListener('visibilitychange', run)
  }
}
