# syntax=docker/dockerfile:1

# The Studio. The development stack runs the Vite dev server, and a release has the built files.
FROM node:24-trixie-slim AS base
ENV PNPM_HOME=/pnpm
RUN npm install --global pnpm@12
WORKDIR /studio
EXPOSE 5173

# The dependencies are in a volume instead of the image, because writing them to a layer takes longer than installing
# them. The store is in the same volume, so that pnpm can use hard links.
FROM base AS dev
COPY frontend ./
CMD ["sh", "-c", "pnpm install --frozen-lockfile --store-dir node_modules/.store --config.confirm-modules-purge=false && pnpm api && exec pnpm dev --host 0.0.0.0"]

FROM base AS build
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN --mount=type=cache,target=/pnpm/store pnpm install --frozen-lockfile
COPY frontend ./
RUN pnpm api && pnpm build

FROM caddy:2.11.9
COPY docker/frontend/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /studio/dist /srv
EXPOSE 5173
