/**
 * Pages load on demand, so a tab left open across a deploy can ask for a file
 * that no longer exists. Reload to get the new build — once per 10 seconds, so
 * a file that is really broken can't cause a reload loop.
 */
export function reloadOnStaleChunk(reload: () => void = () => window.location.reload()): void {
  window.addEventListener('vite:preloadError', (event) => {
    const last = Number(sessionStorage.getItem('chunk-reload') ?? 0);
    if (Date.now() - last < 10_000) return;
    sessionStorage.setItem('chunk-reload', String(Date.now()));
    event.preventDefault();
    reload();
  });
}
