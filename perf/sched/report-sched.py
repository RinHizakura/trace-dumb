#!/usr/bin/env python3

import argparse
from collections import Counter

from sched_trace import IDLE, Trace


def ran_on(thread, num=4):
    """Like 'CPU0', or 'CPU3 50%, CPU0 30%, CPU1 20%' with the share of its running time"""
    cpus = thread.ran_on.most_common()
    if len(cpus) == 1:
        return f"CPU{cpus[0][0]}"
    total = thread.ran_on.total()
    text = ", ".join(f"CPU{cpu} {100 * ms / total:.0f}%" for cpu, ms in cpus[:num] if ms)
    return text + (f", +{len(cpus) - num} more" if len(cpus) > num else "")


def show_overview(trace, sort, num):
    threads = {tid: t for tid, t in trace.threads.items() if tid != IDLE}
    percent = 100 / trace.duration
    per_sec = 1000 / trace.duration

    print("\nCPU usage")
    for cpu in sorted(trace.timeline):
        usage = Counter({tid: t.ran_on[cpu] for tid, t in threads.items() if cpu in t.ran_on})
        print(f"  CPU{cpu:<3} {usage.total() * percent:5.1f}%")
        for tid, ms in usage.most_common(3):
            print(f"         {ms * percent:5.1f}%  {threads[tid].comm} ({tid})")

    columns = {
        "run": lambda t: t.ran_on.total() * percent,
        "wait": lambda t: t.queued() * percent,
        "wakeup": lambda t: t.woken_by.total() * per_sec,
        "migr": lambda t: t.moves.total() * per_sec,
    }
    print(f"\nTop threads by {sort}")
    print(f"{'tid':>8} {'run%':>6} {'wait%':>6} {'wakeup/s':>9} {'migr/s':>7}  {'comm':<16} ran on")
    top = sorted(threads.items(), key=lambda item: columns[sort](item[1]), reverse=True)
    for tid, t in top[:num]:
        run, wait, wakeup, migr = (value(t) for value in columns.values())
        print(f"{tid:>8} {run:>6.1f} {wait:>6.1f} {wakeup:>9.0f} {migr:>7.0f}  "
              f"{t.comm:<16} {ran_on(t)}")


def main():
    parser = argparse.ArgumentParser(description="Show how busy the CPUs and the threads were")
    parser.add_argument("input")
    parser.add_argument("-s", "--sort", choices=["run", "wait", "wakeup", "migr"], default="run",
                        help="sort the thread list by this column (default: %(default)s)")
    parser.add_argument("-n", "--num", type=int, default=10, help="max threads to list")
    args = parser.parse_args()

    trace = Trace(args.input)
    trace.print_summary()
    show_overview(trace, args.sort, args.num)


if __name__ == "__main__":
    main()
