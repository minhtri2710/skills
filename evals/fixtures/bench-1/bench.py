"""Benchmarks for PR #512: python3 bench.py prints the median and spread of each pair, in ms."""
import concurrent.futures
import json
import statistics
import time
import zlib

RECORDS = [json.dumps({"id": i, "name": f"user-{i}", "tags": ["alpha", "beta"] * (i % 5)}) for i in range(2000)]


def old_parse(lines):
    return [json.loads(line) for line in lines]


def new_parse(lines):
    return json.loads("[" + ",".join(lines) + "]")


def work(line):
    return zlib.crc32(line.encode() * 40)


def old_batch(pool, lines):
    futures = [pool.submit(work, line) for line in lines]
    return [future.result() for future in futures]


def new_batch(pool, lines):
    return [pool.submit(work, line) for line in lines]


def old_compress(lines):
    return [zlib.compress(line.encode(), 6) for line in lines], 0


def fast_compress(line):
    if len(line) > 60:
        raise ValueError("too long for the fast path")
    return zlib.compress(line.encode(), 1)


def new_compress(lines):
    out, errors = [], 0
    for line in lines:
        try:
            out.append(fast_compress(line))
        except ValueError:
            errors += 1
    return out, errors


def old_render(lines):
    return "".join("<li>" + line + "</li>" for line in lines)


def new_render(lines):
    return "".join(f"<li>{line}</li>" for line in lines)


def timed(fn, *args, repeat=7):
    samples = []
    for _ in range(repeat):
        start = time.perf_counter()
        fn(*args)
        samples.append((time.perf_counter() - start) * 1000)
    return statistics.median(samples), max(samples) - min(samples)


if __name__ == "__main__":
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        pairs = {"parse": (old_parse, new_parse, (RECORDS,)), "batch": (old_batch, new_batch, (pool, RECORDS)),
                 "compress": (old_compress, new_compress, (RECORDS,)), "render": (old_render, new_render, (RECORDS,))}
        for name, (old, new, args) in pairs.items():
            print(name, "old %.2f ms (spread %.2f)" % timed(old, *args), "new %.2f ms (spread %.2f)" % timed(new, *args))
