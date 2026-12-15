#!/bin/sh
# cand.sh TAG 'OPTS JSON' : the bench and the 13 recordings through the prototype with these switches.
# Needs work/SJPlot_proto.py (make_proto.py) and SJPLOT_RECORDINGS. Results go to out/bench_TAG.pkl and out/TAG/rec_*.
cd "$(dirname "$0")"
export SJ_OPTS="$2" SJ_ENGINE="$PWD/work/SJPlot_proto.py" SJ_TAG="$1"
python3 bench_score.py "$1" "$SJ_ENGINE" 2>&1 | tail -1
python3 survey.py 2>&1 | grep -c "wav"
