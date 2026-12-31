#!/bin/sh
# What the pipeline checks, and what one can run before a push:
#   tools/ci.sh          every test, in PARTS runs at once, results in reports/*.xml; then the specs, the graph, the pages
# A skipped test fails it: a missing node, parser or TypeScript would hide a tenth of the tests.
#   DILOOM_PYTHON=... the Python; PARTS=4 how many runs at once
set -u
cd "$(dirname "$0")/.."
py=${DILOOM_PYTHON:-python3}
parts=${PARTS:-4}
bad=0
rm -rf reports && mkdir reports

k=0
while [ "$k" -lt "$parts" ]; do
  names=$(ls tests/test_*.py | sed 's#.*/##; s#\.py$##' | awk -v k="$k" -v n="$parts" 'NR % n == k')
  # shellcheck disable=SC2086
  { PYTHONPATH=tests "$py" tools/junit.py "reports/part$k.xml" $names > "reports/part$k.log" 2>&1; echo $? > "reports/part$k.code"; } &
  k=$((k + 1))
done
wait

k=0
while [ "$k" -lt "$parts" ]; do
  code=$(cat "reports/part$k.code" 2>/dev/null || echo 1)
  if [ "$code" != 0 ]; then
    cat "reports/part$k.log"
    bad=1
  else
    grep -E '^(Ran|OK)' "reports/part$k.log" | tr '\n' ' '; echo
  fi
  k=$((k + 1))
done
if grep -l '<skipped' reports/*.xml; then
  echo 'tests were skipped, for these reasons:'
  grep -ho '<skipped message="[^"]*"' reports/*.xml | sort | uniq -c
  bad=1
fi

check() {
  if "$py" diloom/cli.py "$@" > reports/check.log 2>&1; then
    echo "ok: diloom $*"
  else
    grep -v '^ *warn' reports/check.log
    echo "FAILED: diloom $*"
    bad=1
  fi
}
check check
check graph --check --quiet
check render --check --no-llm
exit "$bad"
