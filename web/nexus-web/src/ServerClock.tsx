import { useEffect, useState } from 'react';
import { fetchServerClock, formatServerClock, serverClockTime, type ServerClockSample } from './serverClock';

export default function ServerClock() {
  const [sample, setSample] = useState<ServerClockSample | null>(null);
  const [tick, setTick] = useState(() => performance.now());
  useEffect(() => {
    let active = true;
    let busy = false;
    async function sync() {
      if (busy || !active) return;
      busy = true;
      try {
        const result = await fetchServerClock();
        if (active) setSample(result);
      } catch {
        if (active) setSample(null);
      } finally {
        busy = false;
      }
    }
    void sync();
    const clockTimer = window.setInterval(() => setTick(performance.now()), 1000);
    const resyncTimer = window.setInterval(() => void sync(), 30_000);
    const onVisible = () => { if (document.visibilityState === 'visible') void sync(); };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      active = false;
      window.clearInterval(clockTimer);
      window.clearInterval(resyncTimer);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, []);
  const value = serverClockTime(sample, tick);
  const display = value ? formatServerClock(value) : null;
  return (
    <div className="header-server-clock" role="status" aria-label="Nexus server date and time">
      <span className="header-server-clock-date">{display?.date ?? 'Server time unavailable'}</span>
      <strong className="header-server-clock-time">{display?.time ?? '--:--:--'}</strong>
      <small>SERVER · UTC</small>
    </div>
  );
}
