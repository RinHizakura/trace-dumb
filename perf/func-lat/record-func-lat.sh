#!/usr/bin/env bash
# Record the entry and return of a kernel function on the whole system while
# the command runs.
# Example: sudo ./record-func-lat.sh -f arm_smmu_iotlb_sync fio --filename=... --runtime=3

PERF=perf
DATA=/tmp/perf_func_lat_data
OUTPUT=/tmp/perf_func_lat_result
# Use our own group to not touch the probes from others
GROUP=func_lat

if [[ $EUID -ne 0 ]]; then
    echo "This script must be run as root user."
    exit 1
fi

FUNC=
while getopts ":f:" opt; do
    case $opt in
        f) FUNC=$OPTARG ;;
        ?) FUNC=; break ;;
    esac
done
shift $((OPTIND - 1))

if [[ -z $FUNC || $# -eq 0 ]]; then
    echo "Usage: $(basename "$0") -f <function> command..."
    exit 1
fi

trap 'rm -f $DATA; $PERF probe --del "$GROUP:*" 2>/dev/null' EXIT

$PERF probe --del "$GROUP:*" 2>/dev/null
$PERF probe --add "$GROUP:call=$FUNC" || exit 1
# perf appends __return to the name of this one
$PERF probe --add "$GROUP:call=${FUNC}%return" || exit 1

$PERF record -a -c 1 -e "$GROUP:*" -o $DATA -- "$@"

# Output result
echo "# function: $FUNC" > $OUTPUT
$PERF script -i $DATA --ns --show-lost-events -F comm,tid,cpu,time,event >> $OUTPUT || exit 1
echo "Done. Please 'python3 report-func-lat.py $OUTPUT' for the result"
