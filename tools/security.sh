#!/bin/sh
# What an attacker could use, looked for before the code is public: secrets, risky code, dependencies with a known
# flaw, workflows. The same on a computer and in the pipeline:
#   tools/security.sh        every check, then the list of those that failed
# Needs git, npm, gitleaks, and the tools of tools/security-requirements.txt (pip install -r).
# GitHub adds CodeQL, which reads the flow of the data and runs there only.
set -u
cd "$(dirname "$0")/.."
bad=''

check() {
  name=$1; shift
  echo "== $name"
  if "$@"; then echo "ok: $name"; else bad="$bad
  $name"; fi
}

installed() {        # what `pip install diloom` brings today, and its extras
  folder=$(mktemp -d)
  python3 -m venv "$folder/env" && "$folder/env/bin/pip" install -q --disable-pip-version-check '.[lsp,languages]' \
    && "$folder/env/bin/pip" freeze --exclude diloom > "$folder/installed.txt" \
    && pip-audit --progress-spinner off --no-deps --disable-pip -r "$folder/installed.txt"
  code=$?
  rm -rf "$folder"
  return $code
}

npm_audit() { (cd "$1" && npm audit --audit-level "$2"); }

check 'secrets, in every commit' gitleaks git . --no-banner --redact
# left out: SHA-1 names a cache or an id here, it protects nothing; the templates follow the versions of their projects
check 'risky code' semgrep scan --metrics=off --disable-version-check --quiet --error --config p/python \
  --config p/javascript --config p/typescript --config p/command-injection --config p/github-actions \
  --exclude-rule python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 \
  --exclude diloom/templates diloom editors/vscode/src website/scripts .github tools
check 'dependencies of the command' installed
check 'dependencies of the extension' npm_audit editors/vscode high
check 'dependencies of the site' npm_audit website high
check 'GitHub workflows, as GitHub reads them' actionlint
check 'GitHub workflows, as an attacker reads them' zizmor --offline --quiet --min-severity medium .github action.yml

[ -z "$bad" ] && exit 0
echo "FAILED:$bad"
exit 1
