# Deploy the API through GitHub Actions

The workflow targets two Git-backed Render web services. Docker runs locally and in CI. Render keeps its native Python runtime and builds the selected commit from source. Vercel hosts the frontend separately.

## Before the first merge

1. Inspect the existing production service, Vercel Git integration, deploy hooks and any other workflows. Turn off **Auto-Deploy** on both Render services before merging. A push can otherwise release code before the tests finish. Remove duplicate hook triggers. If using Blueprints, review and control automatic Blueprint sync separately. A configuration change can trigger a deploy even when Git auto-deploy is off.
2. Reuse the existing production service. Create one separate staging service with a different name and its own test-only Neon database. Do not apply the production Blueprint as a second production service. Avoid copying live records to staging. Provisioning or changing provider settings can itself cause an initial deploy.
3. Link both services to `tasavvuf/webhook-relay`, branch `master`. Keep root `backend`, runtime Python, `PYTHON_VERSION` set to the existing `3.12.15` pin, build command `pip install -r requirements.txt` and start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT --no-access-log`. Use `/health` on the old release until `/health/ready` exists. The updated [Blueprint](../render.yaml) selects readiness and disables Git auto-deploy.
4. For each service configure `DATABASE_URL` for pooled Neon traffic and `DATABASE_URL_UNPOOLED` for direct table initialization against the same database. Keep both on Render. The existing config enables TLS for Neon and disables statement caches on pooler hosts. Table creation runs at startup. Plan schema changes separately.
5. Set `CORS_ORIGINS` to the matching frontend origins. Narrow `CORS_ORIGIN_REGEX` to the project or set it to `^$` to rely on explicit origins. The existing wildcard permits other Vercel sites. CORS does not authenticate callers.
6. In GitHub, protect `master`, require review of workflow changes and require the `backend`, `frontend` and `containers` checks. Under **Settings → Environments**, create `staging` and `production`. Allow deployment only from `master`. Require a production reviewer where supported. Add the following **environment secrets** in each, using the corresponding service and least-privileged credentials available.

   - `RENDER_API_KEY`
   - `RENDER_SERVICE_ID`

7. Confirm that the service IDs differ. Keep the environments separate from repository secrets. The smoke URL comes from Render's service metadata. GitHub supplies its own read-only workflow token. No Neon URLs, GitHub PAT, deploy hook or Vercel token are required by Actions.
8. After setup and authorization, set the GitHub **repository variable** `RENDER_CD_ENABLED` to `true`. Leave it unset to keep Actions deployments disabled. This switch cannot stop provider-side triggers.

## Release sequence

- A successful push CI run on `master` triggers **Deploy Render**. PRs cannot promote. For a manual run, select **Actions → CI → Run workflow → master**, wait for success, then **Deploy Render → Run workflow → master**. An existing successful trusted CI run for the same SHA also qualifies. Manual CI alone does not release.
- The gate checks the SHA, branch, source repository, event and conclusion against `ci.yml`. The job checks the current head again after each environment approval. Newer commits invalidate stale promotions. One concurrency group spans staging and production.
- The [release client](../scripts/deploy_render.py) checks service settings, follows a matching active deploy, rechecks an already-live commit and stops on a conflicting active deploy. Otherwise it sends one `POST /v1/services/{serviceId}/deploys` with `commitId`. It polls that deploy ID every ten seconds for up to twenty minutes, requires `live` and the exact commit, then runs the probes and demo sink. Production depends on successful staging.
- A failed check stops promotion. A smoke failure can happen **after** a release becomes live. Inspect Render before retrying, especially after a lost API response or cancellation. Follow [rollback](rollback.md) if needed. Keep other release tools disabled to avoid races.

## Frontend release

Use Vercel Root Directory `frontend`, install command `npm ci`, build command `npm run build` and output `dist`. Keep [the Vite rewrites](../frontend/vercel.json). Set public `VITE_API_BASE_URL` to staging for previews and production for the production build. Rebuild when it changes.

Vercel Git deployments run independently of these workflows. To gate both tiers, disable automatic production Git deploys for `master` in Vercel before merging. If that control is unavailable, disconnect automatic Git deployment and use the team's manual release process. After API verification, deploy the reviewed SHA with production configuration and verify the inspector loads. Do not promote a build containing the staging URL. Preview deployments may also run on branch pushes.

## Provider references

[Render Blueprint settings](https://render.com/docs/blueprint-spec) · [Trigger a deploy](https://api-docs.render.com/reference/create-deploy) · [Deployment API schema](https://api-docs.render.com/openapi/render-public-api-1.json) · [Render rollbacks](https://render.com/docs/rollbacks) · [Vercel Git configuration](https://vercel.com/docs/project-configuration/git-configuration)
