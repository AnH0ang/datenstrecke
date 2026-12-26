# The Vite dev server. Only the development stack uses it.
FROM node:24-trixie-slim
RUN npm install --global pnpm@12
WORKDIR /studio
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend ./
EXPOSE 5173
CMD ["sh", "-c", "pnpm api && exec pnpm dev --host 0.0.0.0"]
