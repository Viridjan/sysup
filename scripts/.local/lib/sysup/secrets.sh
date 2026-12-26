# shellcheck shell=bash
# Secret-looking strings (ERE). Sourced by .githooks/pre-commit (blocks commits)
# and sysup (redacts failure reports before they go online). One list for both.
# shellcheck disable=SC2034  # used by the files that source this
SECRET_RE='-----BEGIN [A-Z ]*PRIVATE KEY-----'
SECRET_RE+='|gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,}'
SECRET_RE+='|(^|[^A-Za-z0-9_-])sk-(ant-|proj-)?[A-Za-z0-9_-]{32,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}'
SECRET_RE+='|npm_[A-Za-z0-9]{36}|glpat-[A-Za-z0-9_-]{20,}|sk_(live|test)_[A-Za-z0-9]{24,}|GOCSPX-[A-Za-z0-9_-]{20,}'
SECRET_RE+='|eyJ[A-Za-z0-9_-]{15,}\.eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}'
SECRET_RE+='|^passw = [^[:space:]]'  # nicotine+ password (clean filter missing)
SECRET_RE+='|"(access_?token|refresh_?token|api_?key|client_secret|password)"[[:space:]]*:[[:space:]]*"[^"]{16,}"'
SECRET_RE+='|"web_client_id"[[:space:]]*:[[:space:]]*"[^"]'  # Spotifast (clean filter missing)
# Setting names whose value never goes into a report, short or not. A plain "key" is left out:
# keyboard shortcuts must stay readable.
# shellcheck disable=SC2034
SECRET_NAME_RE='passw|passphrase|pwd|secret|token|credential|cookie|authorization|psk|(api|private|access|client|encryption|license)[_-]?key'
