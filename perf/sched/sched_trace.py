"""Parse the output of record-sched.sh, shared by the report scripts"""

import re
from collections import Counter, defaultdict

IDLE = 0

LINE = re.compile(r"^\s*(.+?)\s+(\d+)\s+\[(\d+)\]\s+([\d.]+):\s+(?:\d+\s+)?sched:(\w+):\s+(.*)$")
# perf prints sched_switch in one of these formats, depending on its version
SWITCH = [
    re.compile(r"prev_comm=(.*) prev_pid=(\d+) .*prev_state=(\S+) ==> next_comm=(.*) next_pid=(\d+)"),
    re.compile(r"(.*):(\d+) \[-?\d+\] (\S+) ==> (.*):(\d+) \[-?\d+\]"),
]
WAKING = re.compile(r"comm=(.*) pid=(\d+) ")
MIGRATE = re.compile(r"comm=(.*) pid=(\d+) .*orig_cpu=(\d+) dest_cpu=(\d+)")


class Thread:
    def __init__(self):
        self.comm = "idle"
        self.ready_at = None        # when it became ready to run without having a cpu
        self.ran_on = Counter()     # cpu -> ms
        self.waited_for = Counter() # tid which had the cpu while this one was ready -> ms
        self.woken_by = Counter()   # comm -> times
        self.moves = Counter()      # description -> times

    def queued(self):
        """Close to run_delay in /proc/<pid>/schedstat"""
        return self.waited_for.total() - self.waited_for[IDLE]


class Trace:
    """All times are in ms"""

    def __init__(self, path):
        self.threads = defaultdict(Thread)
        self.timeline = {}          # cpu -> [(when it got the cpu, tid)], the last is running
        self.start = self.now = None
        self.lost = 0

        with open(path, "r", errors="replace") as file:
            for line in file:
                self.parse(line)

        if self.start == self.now:
            raise SystemExit("No sched events found in the input")
        for cpu, slots in self.timeline.items():
            since, tid = slots[-1]
            self.threads[tid].ran_on[cpu] += self.now - since
        self.duration = self.now - self.start

    def print_summary(self):
        migrations = sum(t.moves.total() for t in self.threads.values())
        print(f"{self.duration / 1000:.3f}s trace, {migrations} migrations")
        if self.lost:
            print(f"WARNING: lost events {self.lost} times, the numbers are too low")

    def parse(self, line):
        self.lost += "PERF_RECORD_LOST" in line
        m = LINE.match(line)
        if not m:
            return
        comm, tid, cpu, time, event, detail = m.groups()
        self.now = float(time) * 1000
        if self.start is None:
            self.start = self.now

        if event == "sched_switch":
            self.on_switch(int(cpu), detail)
        elif event == "sched_waking":
            self.on_waking("idle" if int(tid) == IDLE else comm, detail)
        elif event == "sched_migrate_task":
            self.on_migrate(detail)

    def thread(self, tid, comm):
        thread = self.threads[tid]
        if tid != IDLE:
            thread.comm = comm
        return thread

    def on_switch(self, cpu, detail):
        m = SWITCH[0].search(detail) or SWITCH[1].search(detail)
        assert m, f"unknown sched_switch format: {detail}"
        prev_tid, next_tid = int(m[2]), int(m[5])
        prev, next_ = self.thread(prev_tid, m[1]), self.thread(next_tid, m[4])

        # The first switch tells who had the cpu since the trace started
        slots = self.timeline.setdefault(cpu, [(self.start, prev_tid)])
        prev.ran_on[cpu] += self.now - slots[-1][0]

        # It waits from now on if it was preempted (R), or was already woken up
        # again on its way to sleep. Otherwise it waits from the wakeup.
        if m[3].startswith("R") or prev.ready_at is not None:
            prev.ready_at = self.now

        if next_tid != IDLE and next_.ready_at is not None:
            until = self.now
            for since, tid in reversed(slots):
                next_.waited_for[tid] += until - max(since, next_.ready_at)
                if since <= next_.ready_at:
                    break
                until = since
            next_.ready_at = None

        slots.append((self.now, next_tid))

    def on_waking(self, waker, detail):
        m = WAKING.search(detail)
        thread = self.thread(int(m[2]), m[1])
        thread.ready_at = self.now
        thread.woken_by[waker] += 1

    def on_migrate(self, detail):
        m = MIGRATE.search(detail)
        orig, dest = int(m[3]), int(m[4])
        slots = self.timeline.get(orig)
        holder = self.threads[slots[-1][1]].comm if slots else "unknown"
        self.thread(int(m[2]), m[1]).moves[
            f"CPU{orig} -> CPU{dest}  ({holder} on CPU{orig})"] += 1
