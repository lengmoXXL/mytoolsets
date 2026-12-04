# deploy

## Scope

deploy ships the built site to the configured target.

## Usage

    deploy [--dry-run] <target>

## Limits

- One target per run.
- The build must already exist.

## 常见问题

- **Where does deploy write its log?** To `~/.deploy/logs`.
- **How do I roll back a release?** Restore the previous build, then run deploy again.
