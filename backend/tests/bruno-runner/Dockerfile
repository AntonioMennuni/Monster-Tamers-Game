# Le override correggono le dipendenze transitive vulnerabili del runner Bruno.
FROM node:22-alpine3.24@sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a
RUN apk upgrade --no-cache && npm install --global npm@12.2.3
WORKDIR /opt/bruno
COPY backend/tests/bruno-runner/package*.json ./
RUN npm ci --omit=dev --ignore-scripts --no-fund --no-audit
ENV PATH="/opt/bruno/node_modules/.bin:${PATH}"
WORKDIR /collection
COPY backend/tests/bruno/ ./
COPY backend/tests/bruno-runner/run-bruno.cjs /runner/run-bruno.cjs
USER node
ENTRYPOINT ["node", "/runner/run-bruno.cjs"]
