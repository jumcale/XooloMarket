# `dev` is used by docker-compose.yml; the last stage by docker-compose.prod.yml.
FROM node:24-slim AS dev
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

FROM dev AS build
RUN npm run build

FROM caddy:2-alpine AS prod
RUN adduser -D -u 10001 web && mkdir -p /srv/media && chown -R web /data /config /srv/media
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv/web
USER web
EXPOSE 80 443
