# Historical reports and current instructions

Use the root/component README files, [deployment modes](DEPLOYMENT_MODES.md),
[Pi deployment](../Gateway/docs/DEPLOY_PI.md), and current repository tools for
new work. The repository is now private `ng-gbao/DATN`, checked out at
`/home/shazy/DATN`; `Server/` and `Gateway/` deploy independently.

The following retained evidence describes its execution-time environment:

- [Original integration](INTEGRATION_REPORT.md): former DATN_VMware/SimuGW and
  DATN-Server names were correct during Milestone 02.
- [Monorepo migration](MONOREPO_MIGRATION.md): includes the original remote,
  old mounts, commit references and then-future rename procedure.
- Gateway [audit](../Gateway/docs/AUDIT.md), [refactor](../Gateway/docs/REFACTOR.md),
  [reboot](../Gateway/docs/REBOOT_TEST.md), [durable outbox](../Gateway/docs/DURABLE_OUTBOX_REPORT.md),
  and [audit fixes](../Gateway/docs/AUDIT_FIX.md) retain historical measurements,
  paths and commands. The original [implementation report](../Gateway/docs/IMPLEMENTATION_REPORT.md)
  and [implementation notes](../Gateway/docs/IMPLEMENTATION.md) describe the
  original baseline too. These are not current installation recipes.
- `docs/GITHUB_REPOSITORY_AUDIT.md` is separately preserved local, untracked audit
  evidence. It is intentionally not added by Milestone 03.6.

Historical names and absolute paths remain as evidence; Git history is unchanged.
Generated `.local` evidence is not published. Relative artifact paths in historical
tables are displayed as code rather than links to files absent from a clone.
Physical Pi, radio, ESP32 and microSD measurements still require Milestone 04.
