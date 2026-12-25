# Failure and audit reports

What a run sends online, how it is masked, and the listener.

Related: [audit](audit.md), [menu](menu.md).

## Reports

- **Report identity (2026-12-08).** Anonymous: `_redact` also masks the host name (`<host>`), the header
  says `from: anonymous`; `sysup --report-name NAME` (local `[report] name`, plan env `SYSUP_REPORT_NAME`)
  adds it to the header and title (`… on <profile> (NAME)`).
- **Hardware line (2026-12-25, user).** `_hw_specs`: model, firmware version, CPU, RAM and GPU in the header of every
  report; never serial numbers.
- **Failure reports (2026-12-06).** `_cleanup` → `_send_report` when a run exits nonzero (not 130/143), and
  after every audit (`check()`/`phase_audit` set `_REPORT_AUDIT`, 2026-12-08: title `sysup audit on …: N failed, N warnings`,
  tag `white_check_mark` when clean → the listener notifies at normal urgency):
  audits also run `check_local_changes`: `git diff @{u}` (minus build-times.tsv) + new file NAMES only, staged ones too (`--diff-filter=a`; contents would reach the public topic unfiltered, 2026-12-09), capped
  3000 lines, into the report's `== Local repo changes` section (machines that can't push, e.g. Plancia);
  `curl -T` of a `_redact`ed report (failed `_record`s, `WARNINGS`, `tail -200` log; `$HOME`→`~`, `$USER`→`<user>`,
  `SECRET_RE` from `scripts/.local/lib/sysup/secrets.sh`, also sourced by `.githooks/pre-commit`; values by setting name: `SECRET_NAME_RE`, 2026-12-14, a plain `key` stays readable) to plan env
  `SYSUP_REPORT_URL` = `report_url()`: local `[report] url` (""=off) over `system.toml` `[report] ntfy` (the shared
  public topic, back in the repo since 2026-12-25, user: nothing to type on any PC, and other people's PCs report too; removed 2026-12-23 to 2026-12-25; ntfy.sh topic, no auth; Profile row "Report address" → `sysup.py report-url ADDRESS|new|off|default` (drops the listener's `.last`: ntfy sends no backlog for another topic's id), `new` = random
  `https://ntfy.sh/sysup-<hex>`, the desktop only receives PCs that use its own address, restarts the listener). Receiver: `sysup-reports` (scripts) as user unit `sysup-reports.service` (desktop
  `[systemd].user`): streams `<url>/json?since=<last id|12h>`, saves `~/.local/state/dots/reports/*.txt`, notify-send.
  `.last` (the resume id) moves only after the report file is written, so a failed write is retried (2026-12-13);
  a running listener keeps its old code until `systemctl --user restart sysup-reports`.
