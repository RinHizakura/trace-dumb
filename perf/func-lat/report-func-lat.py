#!/usr/bin/env python3

import argparse
import math
import re
from collections import Counter, defaultdict, namedtuple

LINE = re.compile(r"^\s*(.+?)\s+(\d+)\s+\[(\d+)\]\s+([\d.]+):\s+func_lat:call(__return)?:")

# start and lat are in us
Call = namedtuple("Call", "lat start tid cpu end_cpu")


class Trace:
    def __init__(self, path):
        self.func = "?"
        self.comm = {}
        self.calls = []
        self.start = self.end = None
        self.lost = 0
        self.pending = defaultdict(list)    # tid -> [(start, cpu)], a stack for the recursion

        with open(path, "r", errors="replace") as file:
            for line in file:
                self.parse(line)
        if not self.calls:
            raise SystemExit("No finished calls found in the input")
        self.calls.sort()

    def parse(self, line):
        if line.startswith("# function: "):
            self.func = line.split(": ", 1)[1].strip()
        self.lost += "PERF_RECORD_LOST" in line
        m = LINE.match(line)
        if not m:
            return
        tid, cpu, now = int(m[2]), int(m[3]), float(m[4]) * 1e6
        self.comm[tid] = m[1]
        self.start = now if self.start is None else self.start
        self.end = now
        if not m[5]:
            self.pending[tid].append((now, cpu))
        elif self.pending[tid]:
            start, start_cpu = self.pending[tid].pop()
            self.calls.append(Call(now - start, start, tid, start_cpu, cpu))


def percentile(lats, p):
    """lats must be sorted"""
    return lats[max(math.ceil(len(lats) * p / 100) - 1, 0)]


def show_summary(trace):
    lats = [c.lat for c in trace.calls]
    print(f"{trace.func}: {len(lats)} calls in {(trace.end - trace.start) / 1e6:.3f}s")
    if trace.lost:
        print(f"WARNING: lost events {trace.lost} times, the numbers are not reliable")
    unfinished = sum(len(stack) for stack in trace.pending.values())
    if unfinished:
        print(f"{unfinished} calls without a return are not counted")

    print("\nLatency (us)")
    print(f"  avg {sum(lats) / len(lats):.2f}  min {lats[0]:.2f}  max {lats[-1]:.2f}")
    print("  " + "  ".join(f"p{p} {percentile(lats, p):.2f}" for p in (50, 95, 99, 99.9)))


def show_distribution(trace):
    # Bucket n is for the latency in [2^n, 2^(n+1)) ns
    buckets = Counter(int(math.log2(max(c.lat * 1000, 1))) for c in trace.calls)
    most = max(buckets.values())
    print("\nDistribution (us)")
    for n in range(min(buckets), max(buckets) + 1):
        count = buckets[n]
        bar = "#" * math.ceil(40 * count / most)
        print(f"  {2 ** n / 1000:>10.3f} - {2 ** (n + 1) / 1000:<10.3f} {count:>8} "
              f"{100 * count / len(trace.calls):5.1f}%  {bar}".rstrip())


def show_threads(trace, num):
    threads = defaultdict(list)
    for c in trace.calls:
        threads[c.tid].append(c.lat)
    print("\nTop threads by total time (us)")
    print(f"{'tid':>8} {'calls':>8} {'total':>12} {'avg':>10} {'p50':>10} {'p99':>10} {'max':>10}  comm")
    top = sorted(threads.items(), key=lambda item: sum(item[1]), reverse=True)
    for tid, lats in top[:num]:
        print(f"{tid:>8} {len(lats):>8} {sum(lats):>12.2f} {sum(lats) / len(lats):>10.2f} "
              f"{percentile(lats, 50):>10.2f} {percentile(lats, 99):>10.2f} {lats[-1]:>10.2f}  "
              f"{trace.comm[tid]}")


def show_slowest(trace, num):
    print(f"\nSlowest calls (0ms is {trace.start / 1e6:.6f} in the trace)")
    print(f"{'at':>12} {'latency':>12}  {'cpu':<14} thread")
    for c in reversed(trace.calls[-num:]):
        cpu = f"CPU{c.cpu}" + (f" -> CPU{c.end_cpu}" if c.end_cpu != c.cpu else "")
        print(f"{(c.start - trace.start) / 1000:>10.3f}ms {c.lat:>10.2f}us  {cpu:<14} "
              f"{trace.comm[c.tid]} ({c.tid})")


def main():
    parser = argparse.ArgumentParser(description="Show the latency of the recorded function")
    parser.add_argument("input")
    parser.add_argument("-n", "--num", type=int, default=10, help="max threads and slowest calls to list")
    args = parser.parse_args()

    trace = Trace(args.input)
    show_summary(trace)
    show_distribution(trace)
    show_threads(trace, args.num)
    show_slowest(trace, args.num)


if __name__ == "__main__":
    main()
