FROM node:20-slim
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install --omit=dev --no-audit --no-fund && npm cache clean --force
COPY server.mjs ./
USER 1000:1000
ENV NODE_ENV=production
CMD ["node", "--max-old-space-size=384", "server.mjs"]
