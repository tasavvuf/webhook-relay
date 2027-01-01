"""Release a Git-backed Render service. All API calls target the official host."""

from http.client import HTTPSConnection, HTTPException
import json
import os
import re
import subprocess
import time
from urllib.parse import urlencode

PENDING = {
    "created",
    "queued",
    "build_in_progress",
    "pre_deploy_in_progress",
    "update_in_progress",
}
TERMINAL = {
    "build_failed",
    "pre_deploy_failed",
    "update_failed",
    "canceled",
    "deactivated",
}


def api(path="", body=None):
    # Never retry a POST automatically, even if the response was lost.
    conn = HTTPSConnection("api.render.com", timeout=15)
    headers = {
        "Authorization": "Bearer " + os.environ["RENDER_API_KEY"],
        "Content-Type": "application/json",
    }
    try:
        conn.request(
            "POST" if body else "GET",
            "/v1/services/" + os.environ["RENDER_SERVICE_ID"] + path,
            json.dumps(body) if body else None,
            headers,
        )
        response = conn.getresponse()
        if response.status not in (200, 201, 202):
            raise SystemExit(
                f"Render API returned HTTP {response.status}. Check the service dashboard."
            )
        data = response.read()
        if not data:
            raise SystemExit(
                "No deployment ID returned. Inspect Render before retrying."
            )
        return json.loads(data)
    finally:
        conn.close()


def choose_deploy(sha):
    statuses = urlencode({"status": sorted(PENDING | {"live"})}, doseq=True)
    recent = [item["deploy"] for item in api("/deploys?" + statuses)]
    active = [d for d in recent if d["status"] in PENDING]
    if active:
        if len(active) != 1 or active[0].get("commit", {}).get("id") != sha:
            raise SystemExit("Another release is in progress on Render.")
        print("Following existing deployment.")
        return active[0]["id"]
    for deploy in recent:
        if deploy["status"] == "live":
            if deploy.get("commit", {}).get("id") == sha:
                print("Revision already live. Rechecking health.")
                return deploy["id"]
            break
        if deploy["status"] not in TERMINAL:
            raise SystemExit("Unrecognized Render status. Check the dashboard.")
    return api("/deploys", {"commitId": sha})["id"]


def release(sha, repo):
    service = api()
    trigger = service.get("autoDeployTrigger", service.get("autoDeploy"))
    if trigger not in ("off", "no"):
        raise SystemExit("Disable automatic deployments on Render first.")
    if (
        service["branch"] != "master"
        or service["repo"].removesuffix(".git") != f"https://github.com/{repo}"
    ):
        raise SystemExit("Unexpected Render repository or branch.")
    url = service["serviceDetails"]["url"].rstrip("/")
    if not re.fullmatch(r"https://[a-z0-9-]+\.onrender\.com", url):
        raise SystemExit("Expected the service's Render HTTPS origin.")

    deploy_id = choose_deploy(sha)
    if not re.fullmatch(r"dep-[a-zA-Z0-9-]+", deploy_id):
        raise SystemExit("Invalid deployment ID. Inspect Render before retrying.")
    deadline = time.monotonic() + 1200
    while time.monotonic() < deadline:
        current = api("/deploys/" + deploy_id)
        status = current["status"]
        if status == "live":
            if current["commit"]["id"] != sha:
                raise SystemExit("Live revision does not match CI.")
            print(f"Render reports {sha} live. Running smoke checks.", flush=True)
            subprocess.run(
                ["scripts/smoke-test.sh", url],
                check=True,
                timeout=30,
                env={"PATH": os.environ["PATH"]},
            )
            return
        if status not in PENDING:
            reason = status if status in TERMINAL else "unknown status"
            raise SystemExit(
                f"Render deployment stopped ({reason}). Inspect build and runtime logs."
            )
        print(f"Render status: {status}", flush=True)
        time.sleep(10)
    raise SystemExit(
        "Render did not go live within 20 minutes. Check deployment status."
    )


if __name__ == "__main__":
    if not os.getenv("RENDER_API_KEY") or not re.fullmatch(
        r"srv-[a-zA-Z0-9-]+", os.getenv("RENDER_SERVICE_ID", "")
    ):
        raise SystemExit("Set both Render environment secrets.")
    if not re.fullmatch(r"[0-9a-f]{40}", os.getenv("SHA", "")):
        raise SystemExit("Expected a full Git SHA.")
    try:
        release(os.environ["SHA"], os.environ["GITHUB_REPOSITORY"])
    except (
        OSError,
        HTTPException,
        KeyError,
        ValueError,
        TypeError,
        subprocess.SubprocessError,
    ) as exc:
        raise SystemExit(
            f"Release check failed ({type(exc).__name__}). Inspect Render before retrying."
        ) from None
