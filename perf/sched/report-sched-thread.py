#!/usr/bin/env python3

import argparse
from collections import Counter

from sched_trace import IDLE, Trace

TIME_ROW = "  {name:<26} {val:>8.1f}ms {pct:5.1f}%"
COUNT_ROW = "  {val:>8} {pct:5.1f}%  {name}"


def show(title, counter, row, num=None):
    """Show the top num rows, or all of them in their own order"""
    total = counter.total()
    rows = counter.most_common(num) if num else list(counter.items())
    if len(rows) < len(counter):
        rows.append(("others", total - sum(val for _, val in rows)))
    print(f"\n{title}")
    for name, val in rows:
        print(row.format(name=name, val=val, pct=100 * val / total if total else 0))


def show_thread(trace, tid, num):
    if tid not in trace.threads:
        raise SystemExit(f"tid {tid} is not in the trace")
    t = trace.threads[tid]
    run, ready = t.ran_on.total(), t.waited_for.total()
    wakeups, moves = t.woken_by.total(), t.moves.total()

    print(f"\n{t.comm} ({tid})")
    show(f"State (% of {trace.duration:.1f}ms trace)",
         Counter({"running": run, "ready, not running": ready,
                  "sleeping/blocked": trace.duration - run - ready}), TIME_ROW)
    show(f"Ran on (% of {run:.1f}ms running)",
         Counter({f"CPU{cpu}": ms for cpu, ms in sorted(t.ran_on.items())}), TIME_ROW)
    # (idle): nobody was in the way, it is the time the wakeup itself takes
    show(f"Waited for (% of {ready:.1f}ms ready)",
         Counter({"(idle)" if other == IDLE else f"{trace.threads[other].comm} ({other})": ms
                  for other, ms in t.waited_for.items()}), TIME_ROW, num)
    show(f"Woken by (% of {wakeups} wakeups)", t.woken_by, COUNT_ROW, num)
    show(f"Moved (% of {moves} migrations, {1000 * moves / trace.duration:.0f}/s)",
         t.moves, COUNT_ROW, num)


def main():
    parser = argparse.ArgumentParser(description="Show what one thread was doing")
    parser.add_argument("input")
    parser.add_argument("tid", type=int, help="see report-sched.py for the list")
    parser.add_argument("-n", "--num", type=int, default=10, help="max rows of each table")
    args = parser.parse_args()

    trace = Trace(args.input)
    trace.print_summary()
    show_thread(trace, args.tid, args.num)


if __name__ == "__main__":
    main()
