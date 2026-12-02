"""B009: bounded, read-only Linux host network sampler with local SQLite history.

Only /proc/net/dev, /proc/sys/kernel/random/boot_id and /sys/class/net
are read. No addresses, payloads, IP flow logs, MACs, DNS, destinations or
user-supplied file paths are collected. No privileged operations or capture.

A physical NIC may also have a bridge, VLAN or bond. The physical-total
series sums only *physical* devices once; logical interfaces are displayed
separately and are not included again. All readings are host-only.
"""
from __future__ import annotations

from datetime import datetime, timezone
from contextlib import closing
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import threading
import time

DEVICE = re.compile(r'^[A-Za-z0-9_.:-]{1,15}$')
MAX_INTERFACES = 64
SAMPLE_SECONDS = 10
MAX_SAMPLE_GAP = 120.0
STALE_AFTER_SECONDS = 45.0
WINDOWS = {'24h': ('5m', 300, 86400, 288), '7d': ('1h', 3600, 604800, 168)}
AGGREGATE = '@physical'


def utc(t: float) -> str:
    return datetime.fromtimestamp(t, tz=timezone.utc).isoformat(timespec='seconds')


def _valid_database_path(path: Path) -> None:
    if not path.is_absolute() or path.is_symlink() or path.parent.is_symlink():
        raise ValueError('History path must be absolute and not a symlink')
    if path.exists() and not path.is_file():
        raise ValueError('History target must be a regular file')


def parse_net_dev(raw: str) -> dict[str, tuple[int, int]]:
    """Read only RX and TX byte fields from kernel cumulative counters."""
    result = {}
    for row in raw.splitlines()[2:]:
        if ':' not in row:
            continue
        name, counters = row.split(':', 1)
        name = name.strip()
        if not DEVICE.fullmatch(name) or name == 'lo' or len(result) >= MAX_INTERFACES:
            continue
        values = counters.split()
        if len(values) < 16:
            continue
        try:
            rx = int(values[0]); tx = int(values[8])
            if rx < 0 or tx < 0 or rx >= 2**64 or tx >= 2**64:
                continue
        except ValueError:
            continue
        result[name] = (rx, tx)
    return result


class NetworkMonitor:
    """Sample in a daemon thread; separate request handlers consume cached data.

    Raw counters are not persisted. SQLite stores only interface labels,
    aggregate byte increments and observed durations in 5m / 1h buckets.
    """

    def __init__(self, database: Path, *, proc: Path = Path('/proc'),
                 sys: Path = Path('/sys'), monotonic=time.monotonic, wall=time.time,
                 interval: float = SAMPLE_SECONDS):
        self.database = Path(database)
        self.proc = Path(proc)
        self.sys = Path(sys)
        self.monotonic = monotonic
        self.wall = wall
        self.interval = float(interval)
        if self.interval <= 0 or self.interval > 60:
            raise ValueError('Sample interval must be between 0 and 60 seconds')
        self._lock = threading.RLock()
        self._baseline = None
        self._boot = None
        self._last_time = None
        self._last_wall = None
        self._live = None
        self._stop = threading.Event()
        self._worker = None
        self._last_prune = 0.0
        self._history_ok = True
        self._init_db()

    def _open(self) -> sqlite3.Connection:
        _valid_database_path(self.database)
        conn = sqlite3.connect(str(self.database), timeout=3.0)
        conn.execute('PRAGMA busy_timeout=3000')
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA synchronous=FULL')
        return conn

    def _init_db(self) -> None:
        _valid_database_path(self.database)
        self.database.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        _valid_database_path(self.database)
        if not self.database.exists():
            fd = os.open(self.database, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            os.close(fd)
        with closing(self._open()) as conn, conn:
            version = conn.execute('PRAGMA user_version').fetchone()[0]
            if version > 1:
                raise ValueError('History schema newer than this Nexus build')
            if version == 0:
                if conn.execute("SELECT 1 FROM sqlite_master WHERE name='buckets'").fetchone():
                    raise ValueError('Unversioned history table; refusing migration')
                conn.execute('CREATE TABLE buckets(period TEXT NOT NULL, start_epoch INTEGER NOT NULL, '
                             'interface TEXT NOT NULL, rx_bytes INTEGER NOT NULL CHECK(rx_bytes>=0), '
                             'tx_bytes INTEGER NOT NULL CHECK(tx_bytes>=0), '
                             'observed_millis INTEGER NOT NULL CHECK(observed_millis>=0), '
                             'PRIMARY KEY(period,start_epoch,interface), '
                             "CHECK(period IN ('5m','1h')))")
                conn.execute('PRAGMA user_version=1')
            cols = [r[1] for r in conn.execute('PRAGMA table_info(buckets)')]
            if cols != ['period','start_epoch','interface','rx_bytes','tx_bytes','observed_millis']:
                raise ValueError('Unexpected network history schema')
        os.chmod(self.database, 0o600)

    def _boot_id(self) -> str | None:
        try:
            value = (self.proc / 'sys/kernel/random/boot_id').read_text(encoding='ascii').strip()
        except OSError:
            return None
        # Never publish the boot UUID; only use it to invalidate delta baselines.
        return value if re.fullmatch(r'[a-fA-F0-9-]{36}', value) else None

    def _kind(self, name: str) -> str:
        base = self.sys / 'class' / 'net' / name
        try:
            if (base / 'wireless').is_dir():
                return 'wireless'
            if (base / 'device').exists() or (base / 'device').is_symlink():
                return 'physical'
            if (base / 'bridge').is_dir():
                return 'bridge'
            if (base / 'bonding').is_dir():
                return 'bond'
            uevent = (base / 'uevent').read_text(encoding='ascii')[:1024]
            if 'DEVTYPE=vlan' in uevent:
                return 'vlan'
        except OSError:
            pass
        return 'virtual'

    def _persist(self, increments: dict[str, tuple[int, int]], elapsed: float, now: float) -> None:
        if not increments:
            return
        # No large/malformed time jumps, including suspend, backdated clock
        # adjustments or a moved virtual interface, should fabricate history.
        if not 0.25 <= elapsed <= MAX_SAMPLE_GAP:
            return
        millis = round(elapsed * 1000)
        if millis <= 0:
            return
        now_epoch = int(now)
        with closing(self._open()) as conn, conn:
            for period, seconds in [('5m', 300), ('1h', 3600)]:
                epoch = (now_epoch // seconds) * seconds
                for iface, (rx, tx) in increments.items():
                    conn.execute('INSERT INTO buckets '
                                 '(period,start_epoch,interface,rx_bytes,tx_bytes,observed_millis) '
                                 'VALUES(?,?,?,?,?,?) ON CONFLICT(period,start_epoch,interface) DO UPDATE SET '
                                 'rx_bytes=rx_bytes+excluded.rx_bytes, '
                                 'tx_bytes=tx_bytes+excluded.tx_bytes, '
                                 'observed_millis=observed_millis+excluded.observed_millis',
                                 (period, epoch, iface, rx, tx, millis))
            if now - self._last_prune > 300:
                conn.execute("DELETE FROM buckets WHERE period='5m' AND start_epoch < ?",
                             (now_epoch - 86400 - 300,))
                conn.execute("DELETE FROM buckets WHERE period='1h' AND start_epoch < ?",
                             (now_epoch - 604800 - 3600,))
                self._last_prune = now

    def sample(self) -> dict:
        """One explicit sample: first or reset sample intentionally has no rate."""
        with self._lock:
            t = float(self.monotonic()); wall = float(self.wall())
            try:
                counters = parse_net_dev((self.proc / 'net/dev').read_text(encoding='ascii'))
            except (OSError, UnicodeDecodeError):
                self._baseline = None
                self._last_time = None
                self._live = self._empty('unavailable', wall)
                return dict(self._live)
            boot = self._boot_id()
            if boot is not None and self._boot is not None and boot != self._boot:
                self._baseline = None
                self._last_time = None
                self._last_wall = None
            self._boot = boot
            previous = self._baseline or {}
            elapsed = t - self._last_time if self._last_time is not None else None
            usable = elapsed is not None and 0.25 <= elapsed <= MAX_SAMPLE_GAP
            history_time_ok = (usable and self._last_wall is not None and
                               abs((wall - self._last_wall) - elapsed) <= 5.0)
            self._baseline = counters
            self._last_time = t
            self._last_wall = wall
            details = []
            increments: dict[str, tuple[int, int]] = {}
            for name, (rx, tx) in sorted(counters.items()):
                kind = self._kind(name)
                eligible = kind in ('physical', 'wireless')
                rate_rx = rate_tx = None
                status = 'warming_up'
                if usable and name in previous:
                    drx, dtx = rx - previous[name][0], tx - previous[name][1]
                    if drx >= 0 and dtx >= 0:
                        increments[name] = (drx, dtx)
                        rate_rx = round(drx * 8 / elapsed / 1_000_000, 3)
                        rate_tx = round(dtx * 8 / elapsed / 1_000_000, 3)
                        status = 'available'
                details.append({'name': name, 'kind': kind, 'physical_total': eligible,
                                'status': status, 'rx_mbps': rate_rx, 'tx_mbps': rate_tx})
            observed = [p for p in details if p['physical_total'] and p['status']=='available']
            if observed:
                total_rx = sum(p['rx_mbps'] for p in observed)
                total_tx = sum(p['tx_mbps'] for p in observed)
                physical_increments = [increments[p['name']] for p in observed]
                increments[AGGREGATE] = (sum(x[0] for x in physical_increments),
                                          sum(x[1] for x in physical_increments))
                physical = {'status':'available','rx_mbps':round(total_rx,3),'tx_mbps':round(total_tx,3)}
            else:
                physical = {'status':'warming_up' if details else 'unavailable',
                            'rx_mbps':None,'tx_mbps':None}
            try:
                if history_time_ok:
                    self._persist(increments, elapsed or 0, wall)
                self._history_ok = True
            except (OSError, sqlite3.Error, ValueError):
                # The live rate remains meaningful without a writable history DB.
                self._history_ok = False
            self._live = {'api_version':'v1', 'source':'linux_proc_net_dev',
                          'scope':'nexus_host_interfaces_only','data_simulated':False,
                          'sampled_at':utc(wall), 'status':physical['status'],
                          'physical_totals':physical, 'interfaces':details,
                          'history_recording':'persistent_5m_and_1h' if self._history_ok else 'unavailable',
                          'web_destinations':'not_collected',
                          'client_attribution':'not_available_without_gateway'}
            return dict(self._live)

    @staticmethod
    def _empty(status: str, wall: float) -> dict:
        return {'api_version':'v1','source':'linux_proc_net_dev',
                'scope':'nexus_host_interfaces_only','data_simulated':False,
                'sampled_at':utc(wall),'status':status,
                'physical_totals':{'status':status,'rx_mbps':None,'tx_mbps':None},
                'interfaces':[], 'history_recording':'persistent_5m_and_1h',
                'web_destinations':'not_collected',
                'client_attribution':'not_available_without_gateway'}

    def live(self) -> dict:
        with self._lock:
            if self._live is None:
                return self._empty('warming_up', self.wall())
            if self._last_time is None or self.monotonic() - self._last_time > STALE_AFTER_SECONDS:
                result = dict(self._live)
                result['status'] = 'stale'
                result['physical_totals'] = {'status':'stale','rx_mbps':None,'tx_mbps':None}
                result['interfaces'] = [{**d,'status':'stale','rx_mbps':None,'tx_mbps':None} for d in result['interfaces']]
                return result
            return dict(self._live)

    def history(self, period: str) -> dict:
        if period not in WINDOWS:
            raise ValueError('Unsupported history window')
        resolution, seconds, horizon, max_points = WINDOWS[period]
        t = float(self.wall())
        lower_bound = ((int(t)-horizon) // seconds) * seconds
        items=[]
        try:
            with closing(self._open()) as conn, conn:
                items = conn.execute('SELECT start_epoch,rx_bytes,tx_bytes,observed_millis FROM buckets '
                                     'WHERE period=? AND interface=? AND start_epoch>=? AND start_epoch<=? '
                                     'ORDER BY start_epoch ASC LIMIT ?',
                                     (resolution, AGGREGATE, lower_bound, int(t), max_points+1)).fetchall()
        except (OSError, sqlite3.Error, ValueError):
            return {'api_version':'v1','source':'linux_proc_net_dev','scope':'nexus_host_interfaces_only',
                    'data_simulated':False,'status':'unavailable','period':period,
                    'resolution_seconds':seconds,'points':[], 'sampled_at':utc(t),
                    'aggregate':'physical_nics_only'}
        records = [{'start_epoch':int(epoch),'rx_bytes':int(rx),'tx_bytes':int(tx),
                    'observed_seconds':round(millis/1000,3)}
                   for epoch,rx,tx,millis in items[-max_points:]]
        return {'api_version':'v1','source':'linux_proc_net_dev','scope':'nexus_host_interfaces_only',
                'data_simulated':False,'status':'available' if records else 'collecting',
                'period':period,'resolution_seconds':seconds,'points':records,
                'sampled_at':utc(t),'aggregate':'physical_nics_only'}

    def start(self) -> None:
        if self._worker is not None:
            return
        self._stop.clear()
        self.sample()
        self._worker = threading.Thread(target=self._loop, name='nexus-network-sampler', daemon=True)
        self._worker.start()

    def _loop(self):
        while not self._stop.wait(self.interval):
            try:
                self.sample()
            except Exception:  # noqa: BLE001 - a sensor failure cannot kill Core
                with self._lock:
                    self._live = self._empty('unavailable', self.wall())

    def stop(self) -> None:
        self._stop.set()
        if self._worker is not None:
            self._worker.join(timeout=max(2.0,self.interval + 1))
            self._worker = None


class DisabledNetworkMonitor:
    """When network history is broken, Core and other APIs stay usable.

    Never silently delete/rebuild an operator-owned corrupt history database.
    """
    def live(self) -> dict:
        result = NetworkMonitor._empty('unavailable', time.time())
        result['history_recording'] = 'unavailable'
        return result

    def history(self, period: str) -> dict:
        if period not in WINDOWS:
            raise ValueError('Unsupported history window')
        resolution, seconds, _horizon, _points = WINDOWS[period]
        return {'api_version':'v1','source':'linux_proc_net_dev',
                'scope':'nexus_host_interfaces_only','data_simulated':False,
                'status':'unavailable','period':period,'resolution_seconds':seconds,
                'points':[],'sampled_at':utc(time.time()),
                'aggregate':'physical_nics_only'}

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass
