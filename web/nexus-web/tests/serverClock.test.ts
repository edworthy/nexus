import { describe, expect, it } from 'vitest';
import { formatServerClock, readServerDate, serverClockTime } from '../src/serverClock';

describe('Nexus server date and time', () => {
  it('uses an HTTP Date from the server, not browser local time', () => {
    const sample = readServerDate('Sun, 06 Dec 2026 14:02:00 GMT', 1000);
    const value = serverClockTime(sample, 3500);
    expect(value?.toISOString()).toBe('2026-12-06T14:02:02.500Z');
    expect(formatServerClock(value!)).toEqual({
      date: 'Sun, 06 Dec 2026', time: '14:02:02'
    });
  });

  it('rejects missing, malformed and implausible timestamps', () => {
    expect(() => readServerDate(null, 0)).toThrow();
    expect(() => readServerDate('invalid', 0)).toThrow();
    expect(() => readServerDate('Thu, 01 Jan 1970 00:00:00 GMT', 0)).toThrow();
  });

  it('never fabricates live server time from stale samples', () => {
    const sample = readServerDate('Sun, 06 Dec 2026 14:02:00 GMT', 1000);
    expect(serverClockTime(null, 2000)).toBeNull();
    expect(serverClockTime(sample, 999)).toBeNull();
    expect(serverClockTime(sample, 91_001)).toBeNull();
  });
});
