FROM node:20-slim
WORKDIR /app
COPY package.json package-lock.json* patch-baileys.mjs ./
RUN npm install --omit=dev --no-audit --no-fund && node patch-baileys.mjs && npm cache clean --force
COPY server.mjs ./
USER node
ENV NODE_ENV=production
CMD ["node", "--max-old-space-size=900", "server.mjs"]
