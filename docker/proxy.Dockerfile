# Caddy with the Studio bundle built in.
FROM node:24-trixie-slim AS studio
RUN npm install --global pnpm@12
WORKDIR /studio
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend ./
RUN pnpm api && pnpm build

FROM caddy:2.11.9
COPY Caddyfile /etc/caddy/Caddyfile
COPY docker/studio.caddy /etc/caddy/studio.caddy
COPY --from=studio /studio/dist /srv/frontend
