"""Bounded reuse of immutable plane metrics. Only cold, expensive batches fan out."""
import os
import logging
from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from threading import RLock
from multiprocessing import current_process, get_context
from .solid_analysis import analyze_planes


def resources():
    cores = getattr(os, 'process_cpu_count', os.cpu_count)() or 1
    try:
        if os.name == 'nt':
            import ctypes as c
            from ctypes import wintypes as w
            mask, system = c.c_size_t(), c.c_size_t()
            api = c.windll.kernel32
            if api.GetProcessAffinityMask(w.HANDLE(-1), c.byref(mask), c.byref(system)):
                cores = min(cores, mask.value.bit_count())
            class Memory(c.Structure):
                _fields_ = [('length', w.DWORD), ('load', w.DWORD), ('values', c.c_ulonglong * 7)]
            m = Memory()
            m.length = c.sizeof(m)
            if api.GlobalMemoryStatusEx(c.byref(m)):
                return cores, m.values[1] >> 20
        else:
            cores = min(cores, len(os.sched_getaffinity(0)))
            return cores, os.sysconf('SC_AVPHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') >> 20
    except (OSError, AttributeError, ValueError):
        pass
    return 1, 512


def budget(cores, available_mb):
    # Leave capacity for the OS, GL driver, document and Undo history.
    slots = min(16, cores if cores <= 2 else cores-1, 1 + max(0, (available_mb-768)//256))
    entries = min(32768, max(512, available_mb*2))
    return slots, entries


_cache = OrderedDict()
_lock = RLock()
_limit = budget(*resources())[1]
last_batch = {}


def _store(key, result):
    if len(key[0]) <= 32:
        with _lock:
            _cache[key] = result
            while len(_cache) > _limit:
                _cache.popitem(last=False)
    return result


def analyze_cached(planes, epsilon):
    key = planes, epsilon
    with _lock:
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
            return hit
    return _store(key, analyze_planes(*key))


def _chunk(keys):
    return os.getpid(), [analyze_planes(*key) for key in keys]


def prepare_geometry(brushes):
    """Warm the same cache used by both viewports. Never send document or Qt state."""
    global _limit
    if current_process().name != "MainProcess":
        return
    cores, free = resources()
    slots, limit = budget(cores, free)
    with _lock:
        _limit = limit
        while len(_cache) > limit:
            _cache.popitem(last=False)
        missing = {}
        for brush in brushes:
            if not 4 <= len(brush.planes) <= 32:
                continue
            key = tuple(brush.planes), 1e-6
            if key not in _cache:
                missing[key] = None
                if len(missing) >= limit:
                    break
    keys = list(missing)
    # Approximate work by plane triples relative to a six-plane box.
    work = sum(n*(n-1)*(n-2)//120 for n in map(lambda k:len(k[0]), keys))
    # Starting Windows processes outweighs the savings on small scenes.
    workers = min(slots, work//1200, len(keys)//64) if work >= 4800 else 0
    last_batch.update(cores=cores, available_mb=free, limit=limit, missing=len(keys),
                      workers=0, processes=0, fallback=False)
    if workers < 2:
        return
    batches = [keys[i::workers] for i in range(workers)]
    try:
        # The caller processes its own share while spawned workers compute theirs.
        with ProcessPoolExecutor(max_workers=workers-1, mp_context=get_context('spawn')) as pool:
            pending = [pool.submit(_chunk, batch) for batch in batches[1:]]
            completed = [_chunk(batches[0])] + [job.result() for job in pending]
        for batch, (_, reports) in zip(batches, completed):
            for key, report in zip(batch, reports):
                _store(key, report)
        used = len({pid for pid,_ in completed})
        last_batch.update(workers=workers, processes=used,
                          peak_processes=max(used, last_batch.get("peak_processes", 0)))
    except (RuntimeError, OSError, MemoryError):
        last_batch['fallback'] = True
        logging.getLogger(__name__).warning("Geometry workers unavailable, using local analysis", exc_info=True)
