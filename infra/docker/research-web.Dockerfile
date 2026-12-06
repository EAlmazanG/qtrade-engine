FROM node:25-alpine AS build
WORKDIR /workspace/apps/research-web
ENV NEXT_TELEMETRY_DISABLED=1
COPY apps/research-web/package.json apps/research-web/package-lock.json ./
RUN npm ci
COPY apps/research-web ./
COPY apps/ops-web/ops.js apps/ops-web/site.css /workspace/apps/ops-web/
RUN npm run build

FROM node:25-alpine AS runtime
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0
COPY --from=build --chown=node:node /workspace/apps/research-web/.next/standalone ./
COPY --from=build --chown=node:node /workspace/apps/research-web/.next/static ./.next/static
COPY --from=build --chown=node:node /workspace/apps/research-web/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
