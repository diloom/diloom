#!/bin/sh
# Run the tests of diloom, from a checkout or from a worktree of the agent.
#   tools/test.sh                      all the tests
#   tools/test.sh tests.test_agent     a module, a class or a test (unittest names)
#   DILOOM_JUNIT=out.xml tools/test.sh  the same, the results also written as JUnit XML
#                                      (for diloom proofs stamp --results out.xml)
# The Python is DILOOM_PYTHON, else the .venv of this checkout, else the .venv
# of the main checkout (an agent worktree has none), else python3.
set -e
here=$(cd "$(dirname "$0")/.." && pwd)
main=$(cd "$here" && cd "$(git rev-parse --git-common-dir)/.." && pwd)
py=${DILOOM_PYTHON:-}
for candidate in "$here/.venv/bin/python" "$main/.venv/bin/python"; do
  [ -z "$py" ] && [ -x "$candidate" ] && py=$candidate
done
py=${py:-python3}
cd "$here"
if [ -n "${DILOOM_JUNIT:-}" ]; then
  exec "$py" tools/junit.py "$DILOOM_JUNIT" "$@"
fi
if [ $# -eq 0 ]; then
  exec "$py" -m unittest discover -s tests
fi
exec "$py" -m unittest "$@"
