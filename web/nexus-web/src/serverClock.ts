/** Server-sourced clock: never substitute browser wall time for a missing server timestamp. */
export type ServerClockSample = { epochMs: number; observedAt: number };

export function readServerDate(value: string | null, observedAt: number): ServerClockSample {
  if (!value) throw new Error('Server did not supply an HTTP Date header');
  const epochMs = Date.parse(value);
  if (!Number.isFinite(epochMs) || epochMs < Date.UTC(2020, 0, 1))
    throw new Error('Server supplied an invalid date');
  return { epochMs, observedAt };
}

export function serverClockTime(sample: ServerClockSample | null, now: number): Date | null {
  if (!sample) return null;
  const elapsed = now - sample.observedAt;
  // Background-tab suspension and failed resyncs must not display stale "live" time.
  if (!Number.isFinite(elapsed) || elapsed < 0 || elapsed > 90_000) return null;
  return new Date(sample.epochMs + elapsed);
}

/** Authenticated, same-origin call. The HTTP Date is issued by the Nexus gateway. */
export async function fetchServerClock(): Promise<ServerClockSample> {
  const response = await fetch('/api/v1/auth/me', {
    credentials: 'same-origin', cache: 'no-store', redirect: 'error',
    headers: { Accept: 'application/json' }
  });
  if (!response.ok) throw new Error('Nexus gateway clock not accessible');
  return readServerDate(response.headers.get('Date'), performance.now());
}

export function formatServerClock(value: Date): { date: string; time: string } {
  return {
    date: new Intl.DateTimeFormat('en-GB', {
      weekday: 'short', day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC'
    }).format(value),
    time: new Intl.DateTimeFormat('en-GB', {
      hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23', timeZone: 'UTC'
    }).format(value),
  };
}
