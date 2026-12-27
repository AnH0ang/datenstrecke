# syntax=docker/dockerfile:1

# Caddy with the Studio bundle built in.
FROM node:24-trixie-slim AS studio
ENV PNPM_HOME=/pnpm
RUN npm install --global pnpm@12
WORKDIR /studio
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN --mount=type=cache,target=/pnpm/store pnpm install --frozen-lockfile
COPY frontend ./
RUN pnpm api && pnpm build

FROM caddy:2.11.9
COPY docker/proxy/Caddyfile docker/proxy/studio.caddy /etc/caddy/
COPY --from=studio /studio/dist /srv/frontend
