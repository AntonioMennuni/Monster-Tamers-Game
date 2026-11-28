# Le override correggono le dipendenze transitive vulnerabili del runner Bruno.
FROM node:26-alpine3.24@sha256:6bd9ab43c0ec0190ca7b2d193906cb8b7edf6e7f4afa43ddeccd6452710bffb5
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
