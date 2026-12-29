# Deploying XooloMarket on one server

One Linux server (VPS) runs everything in Docker: Caddy (HTTPS, the web app, photos), the API and PostgreSQL 16. Payments stay simulated: nothing here moves real money.

## 1. What you need

- A server with 2 GB of RAM or more, Ubuntu 24.04 or similar, and [Docker Engine with the Compose plugin](https://docs.docker.com/engine/install/).
- A domain whose DNS A record (and AAAA, if the server has IPv6) points at the server. Caddy can't get a certificate until it does.
- Ports 22, 80 and 443 open, and no others. PostgreSQL and the API are not published. Docker opens published ports past `ufw`, so also use your provider's firewall.

## 2. First deploy

```bash
git clone <your repository> xoolomarket && cd xoolomarket
cp .env.production.example .env.production
chmod 600 .env.production
openssl rand -hex 32          # run twice: POSTGRES_PASSWORD and JWT_SECRET
nano .env.production          # set SITE_ADDRESS and the two secrets
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```

The `migrate` container brings the database up to date and exits. The API starts only if that worked, and the web server only once the API can reach the database.

Save yourself some typing for the rest of this page:

```bash
alias dc='docker compose -f docker-compose.prod.yml --env-file .env.production'
```

Create the first admin. It asks for a password of 10 characters or more:

```bash
dc exec api python -m app.cli create-admin --email you@example.com --name "Your Name"
```

Then check it:

```bash
dc ps                                      # api is "healthy", migrate has exited with 0
curl -fsS https://YOUR_DOMAIN/readyz       # {"status":"ready"}
```

Don't run `app.seed` here. It creates accounts with a known password, and it refuses to run in production.

## 3. Updating

Back up first (section 4), then:

```bash
git pull
dc up -d --build
```

Migrations run by themselves before the new API starts. The site is unavailable for a few seconds.

**Going back:** check out the previous commit and run `dc up -d --build` again. If the update included a migration, first run `dc run --rm migrate alembic downgrade <previous revision>` while still on the *new* code. A downgrade can drop columns and the data in them, so restoring the backup is often the better choice.

## 4. Backups

Three things can't be rebuilt: the database, the photos and `.env.production`. Keep copies **on another machine**, because a backup on the same server is lost with it.

```bash
# backup.sh, daily from cron:  15 2 * * *  /home/you/xoolomarket/backup.sh
#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
dc() { docker compose -f docker-compose.prod.yml --env-file .env.production "$@"; }
umask 077; mkdir -p backups; day=$(date +%F)
dc exec -T postgres pg_dump -U xoolomarket -Fc xoolomarket > "backups/db-$day.dump"
dc exec -T api tar -C /data -cf - media > "backups/media-$day.tar"   # skip when photos are on S3
find backups -type f -mtime +14 -delete
# then copy backups/ off this server, for example with rclone or restic
```

The dump holds phone numbers and exact locations. Encrypt it before it leaves the server.

**Restore** (this replaces the current database):

```bash
dc stop api web
dc exec -T postgres pg_restore -U xoolomarket -d xoolomarket --clean --if-exists < backups/db-DATE.dump
dc up -d
dc exec -T api tar -C /data -xf - < backups/media-DATE.tar
```

Practice a restore before you need one.

## 5. Photos on S3 (optional)

By default photos live in the `media` volume and Caddy serves them. For S3, R2, MinIO or Spaces, set `STORAGE_BACKEND=s3` and the `S3_*` values, then choose one:

- **Public bucket or CDN:** set `S3_PUBLIC_BASE_URL`, and allow public reads in the bucket's policy. The app doesn't set per-object permissions.
- **Private bucket:** leave `S3_PUBLIC_BASE_URL` empty. Links are signed and last one hour.

Either way, set `MEDIA_ORIGIN` to the scheme and host in those links (for example `https://photos.example.com`), or browsers will block the images. Existing photos are not moved for you. S3 has only been tested against a fake client, so upload a photo and look at it before you rely on it.

## 6. Settings to know about

- **Rate limits** are counted in memory, which is correct for the single API process used here. They reset on restart. Before running more than one process, set `REDIS_URL`; the image already includes the client library.
- **WhatsApp:** needs all three `WHATSAPP_*` values. Meta delivers free text only within 24 hours of the person's last message to you. Other messages need approved templates, which aren't built yet.
- **AI writing assistant:** set `LLM_PROVIDER=anthropic` and `LLM_API_KEY`. Each person gets 20 texts a day.
- **Another proxy or CDN in front of Caddy** hides visitors' addresses, so the sign-in limits would count everyone as one person. Set Caddy's `trusted_proxies` first.

## 7. Logs and problems

```bash
dc logs -f api           # one JSON line per request, with a request_id
dc logs web              # certificate problems show up here
```

Logs hold no phone numbers, emails, tokens or request bodies. Errors show the type and the place, not the message, because database messages quote the row. The `X-Request-ID` response header matches `request_id` in the log.

| Symptom | Likely cause |
|---|---|
| Certificate errors | DNS doesn't point here yet, or port 80 is closed |
| `migrate` exited with an error | `dc logs migrate`; the old data is untouched |
| "password authentication failed" | `POSTGRES_PASSWORD` changed after the first start. It is only read when the volume is created |
| Photos don't load with S3 | `MEDIA_ORIGIN` is missing or wrong |
| Everyone was signed out | `JWT_SECRET` changed |
