#!/usr/bin/env bash

PERF=perf
DATA=/tmp/perf_sched_data
OUTPUT=/tmp/perf_sched_result

if [[ $EUID -ne 0 ]]; then
    echo "This script must be run as root user."
    exit 1
fi

if [[ $# -eq 0 ]]; then
    echo "Usage: $(basename "$0") command..."
    echo "Record the scheduling events of the whole system while the command runs."
    echo "Use 'sleep 1' as the command to look at what is already running."
    exit 1
fi

# -c 1 records every event. Don't use -F, it only samples the tracepoints.
$PERF record -a -c 1 -m 4M -o $DATA \
    -e sched:sched_switch -e sched:sched_waking -e sched:sched_migrate_task \
    -- "$@" || exit 1

# Output result
$PERF script -i $DATA --show-lost-events > $OUTPUT || exit 1
rm -f $DATA
echo "Done. Please 'python3 report-sched.py $OUTPUT' for the result"
