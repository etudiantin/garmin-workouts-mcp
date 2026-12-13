# Deployment Guide — garmin-workouts-mcp on Synology

Deploys the MCP server as a Docker container on a Synology NAS, exposed over HTTPS
with Bearer token authentication (see "Security notes" below).

---

## Architecture

```
Claude client (Desktop / Claude.ai)
    ↓ HTTPS  https://workouts.yourdomain.tld/?token=TOKEN
Synology Reverse Proxy  (SSL termination, DSM Application Portal)
    ↓ HTTP  localhost:8001
garmin-workouts-mcp-fork  (Docker container)
    ├── start.py           FastMCP HTTP + BearerAuthMiddleware
    ├── /garth             garth OAuth tokens (volume)
    └── /data/coach.db     coach training log, SQLite (volume deploy/synology/data)
```

---

## Prerequisites

- Synology NAS with Container Manager (Docker) and SSH access
- Domain `workouts.yourdomain.tld` pointing to the NAS (DNS + port-forward 443)
- Synology Application Portal → Reverse Proxy rule:
  - Source: HTTPS `workouts.yourdomain.tld:443`
  - Destination: HTTP `localhost:8001`
  - Custom headers: `Upgrade: $http_upgrade`, `Connection: $connection_upgrade`

---

## Initial Deployment

### 1. Configure local instance file

```bash
cp deploy/synology/.env.example deploy/synology/.env
# Edit .env: set API_TOKEN, DOMAIN, NAS_HOST, NAS_USER, NAS_PATH, GITHUB_REPO
```

Generate a token:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

### 2. Get the repo onto the NAS

If your NAS has a working `git` + SSH/SFTP setup, the simple path is:

```bash
source deploy/synology/.env
ssh ${NAS_USER}@${NAS_HOST} "git clone ${GITHUB_REPO} ${NAS_PATH} && mkdir -p ${NAS_PATH}/deploy/synology/garth ${NAS_PATH}/deploy/synology/logs"
```

**If `git` is not installed on the NAS** (check with `ssh ${NAS_USER}@${NAS_HOST} "which git"` — some
Synology units genuinely have no `git` binary and no package for it — see "Known Issues" below),
transfer the repo as a tar archive instead, over a plain SSH pipe (works even if the SFTP
subsystem is disabled, which also happens on some units):

```bash
source deploy/synology/.env
ssh ${NAS_USER}@${NAS_HOST} "mkdir -p ${NAS_PATH}/deploy/synology/garth ${NAS_PATH}/deploy/synology/logs"
git archive --format=tar HEAD -o /tmp/garmin-workouts-mcp-deploy.tar
cat /tmp/garmin-workouts-mcp-deploy.tar | ssh ${NAS_USER}@${NAS_HOST} "cat > /tmp/deploy.tar"
ssh ${NAS_USER}@${NAS_HOST} "cd ${NAS_PATH} && tar -xf /tmp/deploy.tar && rm -f /tmp/deploy.tar"
rm -f /tmp/garmin-workouts-mcp-deploy.tar
```

This gives you a working tree at `NAS_PATH` without a `.git` directory. That's fine — `update.sh`
(see below) uses the same tar-over-SSH method for subsequent updates, so it never needs `git` on
the NAS side.

### 3. Copy .env to NAS

```bash
source deploy/synology/.env
scp deploy/synology/.env ${NAS_USER}@${NAS_HOST}:${NAS_PATH}/deploy/synology/.env
```

If `scp` fails with `subsystem request failed on channel 0` (SFTP disabled — see "Known Issues"),
use the same SSH-pipe trick instead:

```bash
source deploy/synology/.env
cat deploy/synology/.env | ssh ${NAS_USER}@${NAS_HOST} "cat > ${NAS_PATH}/deploy/synology/.env"
```

### 4. First Garmin authentication (if garth tokens are missing)

Run interactively so garth can handle 2FA prompts:

```bash
source deploy/synology/.env
ssh -t ${NAS_USER}@${NAS_HOST} "
  /usr/local/bin/docker run --rm -it \
    -e GARTH_HOME=/garth \
    -v ${NAS_PATH}/deploy/synology/garth:/garth \
    garmin-workouts-mcp:fork-strength \
    python -c \"
import garth
garth.login('your_email@garmin.com', 'your_password')
garth.save('/garth')
print('Tokens saved.')
\"
"
```

### 5. Build and start

```bash
source deploy/synology/.env
ssh ${NAS_USER}@${NAS_HOST} "
  cd ${NAS_PATH}
  /usr/local/bin/docker compose -f deploy/synology/docker-compose.yml up -d --build
"
```

### 6. Verify

```bash
source deploy/synology/.env

# No token → must return 401
curl -s -o /dev/null -w '%{http_code}' https://${DOMAIN}/

# With token → must return non-401 (200 or 406 from curl which doesn't speak SSE)
curl -s -o /dev/null -w '%{http_code}' "https://${DOMAIN}/?token=${API_TOKEN}"
```

---

## Claude Client Configuration

### Claude Desktop

`%APPDATA%\Claude\claude_desktop_config.json` (Windows) or
`~/Library/Application Support/Claude/claude_desktop_config.json` (macOS):

```json
{
  "mcpServers": {
    "garmin-workouts": {
      "url": "https://workouts.yourdomain.tld/?token=YOUR_TOKEN"
    }
  }
}
```

The `MCP_URL` value in your `.env` is the exact string to use here.

### Claude.ai (web)

**Settings → Connectors → Add custom connector** → paste `MCP_URL` from `.env`.

---

## Maintenance

### Update to latest code

```bash
bash deploy/synology/update.sh
```

This pushes local commits to `origin main`, then transfers the current commit to the NAS as a
tar archive over a plain SSH pipe (not `git pull` — see "Known Issues" below), extracts it in
place at `NAS_PATH` (only adds/overwrites tracked files — never touches `.env`, `garth/`,
`logs/`, `data/` or `.git` on the NAS), ensures the `garth/`, `logs/` and `data/` bind-mount
directories exist,
rebuilds and restarts the container, then prints the last 5 log lines. Reads `NAS_HOST`,
`NAS_USER`, `NAS_PATH` and `NAS_PORT` (SSH port, default 22) from `.env`.

If only `.env` or `docker-compose.yml` changed (no Python code), skip the rebuild:

```bash
bash deploy/synology/update.sh --no-rebuild
```

### Training log (coach database)

The `coach_*` tools keep the coach's strategy, journal and every imported Garmin set in one
SQLite file, `deploy/synology/data/coach.db` on the NAS (`/data/coach.db` in the container). It
survives rebuilds and is never touched by `update.sh`. Back up the `deploy/synology/data` folder
with Hyper Backup. The first full import of Garmin history can take a minute or more, longer than
a Claude client may wait for one tool call; run it once in the container:

```bash
ssh ${NAS_USER}@${NAS_HOST} "/usr/local/bin/docker exec garmin-workouts-mcp-fork python -c \
  'from garmin_workouts_mcp import garmin_client, training_log as t; print(t.sync_activities(t.connect(), garmin_client.connectapi)[\"imported\"])'"
```

### Rotate the Bearer token

1. Generate a new token: `python -c "import secrets; print(secrets.token_hex(32))"`
2. Update `API_TOKEN` in `deploy/synology/.env` (local + NAS copy)
3. Restart the container:
   ```bash
   source deploy/synology/.env
   ssh ${NAS_USER}@${NAS_HOST} "
     cd ${NAS_PATH}
     /usr/local/bin/docker compose -f deploy/synology/docker-compose.yml up -d
   "
   ```
4. Update the URL in your Claude client config.

### Renew Garmin session (garth tokens expired)

```bash
source deploy/synology/.env
ssh -t ${NAS_USER}@${NAS_HOST} "
  /usr/local/bin/docker exec -it garmin-workouts-mcp-fork python -c \"
import garth
garth.login('your_email@garmin.com', 'your_password')
garth.save('/garth')
print('Done.')
\"
"
```

No container restart is needed afterwards: every Garmin call reloads the session from `/garth`
when it is missing or rejected (HTTP 401). Check with the `garmin_status` tool, which reports
`connected`, the account display name or the error, and the versions in use.

### View logs

```bash
source deploy/synology/.env
ssh ${NAS_USER}@${NAS_HOST} "/usr/local/bin/docker logs garmin-workouts-mcp-fork --tail 50 -f"
```

---

## Security notes

- `start.py` refuses every request unless it carries the token, either as
  `Authorization: Bearer <API_TOKEN>` or as `?token=<API_TOKEN>`; the comparison is
  constant-time. Without `API_TOKEN` the server answers 500 to everything.
- The query-string form exists because Claude.ai connectors cannot send custom headers. Its
  drawback: the token appears in the reverse proxy's access logs and in the client's saved
  URL. Treat both as secret, and rotate the token (see above) if either leaks.
- `.dockerignore` keeps `.env`, `garth/`, `data/` and `logs/` out of the image: they reach the
  container only through the volumes declared in `docker-compose.yml`.
- 2FA accounts: prefer garth tokens in `garth/` over `GARMIN_EMAIL` / `GARMIN_PASSWORD`.

## Notes

- Garmin may keep a deleted workout readable by its ID for a while, even though it is no
  longer listed.
- Exercise validation uses the `garmin_exercises_keys_en_fr.csv` packaged with the code: no
  extra file or variable is needed. `GARMIN_STRENGTH_EXERCISES_CSV` only overrides it.

---

## Known Issues

These were discovered while deploying the payload-logging feature (2026-07-05) and are specific
to this NAS's environment, not to the application code:

- **No `git` binary on the NAS.** `which git` returns nothing, and no Synology package or
  entware/opkg install provides one. `git clone`/`git pull` cannot be run on the NAS itself.
  `update.sh` works around this by archiving the repo locally (`git archive`) and streaming it
  over a plain SSH pipe instead — see "Get the repo onto the NAS" above. If you later install a
  `git` package on the NAS, you can switch `update.sh` back to `git pull` if you prefer.
- **SFTP subsystem disabled → `scp`/`rsync` fail** with `subsystem request failed on channel 0`.
  Any file transfer to the NAS must go through a plain SSH pipe (`cat file | ssh host "cat >
  dest"`) rather than `scp`/`rsync`, until/unless the SFTP subsystem is enabled in the NAS's SSH
  server config.
- **Synology's Docker will not auto-create bind-mount host directories.** Unlike some Docker
  setups, `docker compose up` fails with `Bind mount failed: '<path>' does not exist` if a
  `volumes:` host path (e.g. `./garth`, `./logs`) doesn't already exist. Always
  `mkdir -p` the host-side directories before `docker compose up` — `update.sh` does this
  automatically now.

---

## Files

```
deploy/synology/
├── DEPLOY.md            ← this guide
├── Dockerfile           ← builds the image (python:3.13-slim, exposes 8001; see /.dockerignore)
├── docker-compose.yml   ← service definition (loads .env for API_TOKEN, mounts garth/, data/ and logs/)
├── update.sh            ← push + tar-over-SSH deploy + rebuild (see "Known Issues")
├── start.py             ← FastMCP HTTP server + BearerAuthMiddleware
├── .env                 ← instance-specific secrets (NOT committed)
├── .env.example         ← template for .env
├── garth/               ← garth OAuth tokens (volume mount, NOT committed)
├── data/                ← coach.db training log (volume mount, NOT committed)
└── logs/                ← strength workout payload corpus (volume mount, NOT committed,
                            append-only — see GARMIN_STRENGTH_PAYLOAD_LOG_DIR in README)
```
