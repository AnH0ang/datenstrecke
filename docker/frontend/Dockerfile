# syntax=docker/dockerfile:1

# The Studio. The development stack stops at the Vite dev server, and a release goes on to the built files.
FROM node:24-trixie-slim AS dev
ENV PNPM_HOME=/pnpm
RUN npm install --global pnpm@12
WORKDIR /studio
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN --mount=type=cache,target=/pnpm/store pnpm install --frozen-lockfile
COPY frontend ./
EXPOSE 5173
CMD ["sh", "-c", "pnpm api && exec pnpm dev --host 0.0.0.0"]

FROM dev AS build
RUN pnpm api && pnpm build

FROM caddy:2.11.9
COPY docker/frontend/Caddyfile /etc/caddy/Caddyfile
COPY --from=build /studio/dist /srv
EXPOSE 5173
