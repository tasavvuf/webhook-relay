# Recover a release

## Practice locally

Run from a Git checkout containing the committed scripts. The drill needs port 18081 and enough disk for two backend images and a temporary database.

```bash
scripts/demo-rollback.sh
```

The script makes an isolated local clone under `.relay/` and a unique Compose project. It deploys the committed HEAD, changes the readiness query to divide by zero in the clone, then commits and deploys that broken revision there. An arbitrary build failure cannot pass the drill. It checks that the candidate was recorded, the healthy SHA stayed unchanged and readiness returned HTTP 503. It restores the healthy image, reruns smoke tests and compares the running container's image ID with the original image. Expect a deliberately unhealthy container followed by `Verified recovery` and a zero exit status.

The exit trap stops only the drill project. It retains its isolated volume, local clone, credentials and image tags for inspection. Repeated runs consume disk. The script prints the project name and location. It does not delete database volumes or change the original branch.

## Deploy or undo one local backend release

```bash
scripts/deploy-local.sh
# After committing the next backend revision
scripts/deploy-local.sh
# If the candidate failed or the new release needs to be undone
scripts/rollback-local.sh
scripts/smoke-test.sh
```

- Deployment uses `git archive` of the committed backend. Uncommitted changes are excluded. The script builds `webhook-relay:<full SHA>` only when absent and checks its revision label before use. Tags are immutable by convention on the local daemon. Do not retag or prune recovery images.
- `.relay/<project>/candidate` records a pending change. A failed candidate leaves the prior `healthy` file intact. After health and smoke checks pass, the prior distinct healthy SHA becomes `previous` and the new SHA becomes `healthy`. A project lock prevents concurrent local operations.
- After a failed activation, rollback restores `healthy`. After a successful activation, rollback returns to `previous`. A first deployment has no earlier release to restore. If a build failed before activation, check the running version before requesting an undo. A missing image or history stops recovery.
- `scripts/start.sh` starts the development tag and frontend. Use `deploy-local.sh` and `rollback-local.sh` for versioned backend releases. Switching images can briefly interrupt service. Compose configuration, frontend, secrets and database state remain separate.

## Manual Render recovery

1. Pause new releases by disabling `RENDER_CD_ENABLED`. Check for pending approvals and active deployments in both systems. Cancel or resolve the bad rollout before another deploy. Turning off the variable does not cancel a running job.
2. Identify the last healthy commit and verify database compatibility. On the affected service's **Deploys** page, choose **Rollback** beside that eligible deploy. Review the target, then confirm **Rollback to this deploy**. Inspect environment changes separately. If the artifact has expired or is ineligible, revert the bad change through a reviewed commit and release that new SHA through CI and staging.
3. Wait for Render to report the correct deployment live. Compare its commit with the intended revision. Run `scripts/smoke-test.sh https://YOUR-SERVICE.onrender.com` and inspect request status, latency and delivery failures. Restore a compatible frontend separately if needed.
4. Check pending and retrying events before any replay. A downstream receiver may have accepted an earlier attempt. Check its relay event ID first. Fix or revert the offending commit in Git before re-enabling the workflow. Keep Render auto-deploy off.

Render provides a [rollback operation](https://render.com/docs/rollbacks). The workflow deliberately leaves the recovery decision to an operator. It never claims that a failed check rolled back production.

## Database limits

Code rollback cannot undo writes, remove duplicate side effects or reverse a migration. Keep old and new versions compatible through additive migrations, backfill and delayed column removal. Back up and test restores before destructive schema changes. If the old code cannot read the current schema, pause promotion and plan a forward fix or separately approved database recovery. Never erase the volume to make checks pass.
