# Troubleshooting

Start with the default local project. Adapt the env file and `-p` project flag if using `RELAY_PROJECT`.

```bash
docker info
docker compose version
docker compose --env-file .relay/webhook-relay/local.env config --quiet
docker compose --env-file .relay/webhook-relay/local.env ps
docker compose --env-file .relay/webhook-relay/local.env logs --tail=60 backend
scripts/healthcheck.sh
```

Use `config --quiet` because full Compose output contains interpolated credentials. Avoid shell tracing and full environment dumps. Redact provider and database logs before sharing.

| Symptom | What to check |
| --- | --- |
| Missing env file | Run `scripts/setup.sh` once. If the database volume already exists, recover the matching local password file before starting. A new password in Compose cannot change an initialized database. |
| Port occupied | Export `RELAY_PORT=18000` and/or `RELAY_UI_PORT=15173` before starting. Use the same shell for probes. The backend listens on 8000 inside Compose. |
| Health check fails during startup | Check Postgres health first. The backend creates tables during lifespan startup. A broken direct URL can prevent it from listening at all. |
| Live returns 200, ready returns 503 | Check pooled URL, database availability, TLS, pool exhaustion and Neon wake-up latency. Readiness requires a query within two seconds. Retry after wake-up. |
| Browser cannot reach API | Check the Vite proxy or rebuild Vercel with the correct public base URL. Check exact CORS origins and use localhost or HTTPS for browser signing. |
| Signature rejected | Sign the exact transmitted bytes, including whitespace, and send `X-Webhook-Signature` with the `sha256=` prefix. |
| Delivery retries | Look up `X-Request-ID` in the JSON logs. Check the failure category and destination availability. Inside a container, localhost means that container. |
| Duplicate ignored | The endpoint already saw that key or the same fallback body. Inspect the existing event. Use replay only after checking downstream effects. |
| Deployment skipped or blocked | Check the opt-in variable, matching master CI SHA, environment rules, latest branch head, service repository, auto-deploy setting and pending Render operations. See [deployment](deployment.md). |
| Smoke test failed after release | Confirm the active SHA and health on Render. Stop promotion and use the [recovery procedure](rollback.md). |
| Docker reports no space | Inspect `docker system df` and host capacity. Keep rollback images and named volumes. Avoid broad prune commands. |
| Package install fails TLS verification behind a proxy | Use the approved CA bundle. Both Dockerfiles accept an optional BuildKit secret named `build_ca`. Never disable TLS verification or copy private configuration into the image. |

Logs include UTC timestamps, generated request IDs, HTTP status, route templates and milliseconds until response start. Worker events add attempt, delay, response status and HTTP, network or timeout categories. The acknowledgement time excludes subsequent delivery. Detailed event content remains in the inspector database. Restrict access and use synthetic data.
