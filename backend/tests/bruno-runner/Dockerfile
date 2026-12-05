# Overrides pin patched transitive dependencies used by the Bruno runner.
FROM node:26-alpine3.24@sha256:0b8e30cad39525bc7475b098af04fae90f37a981945a51bc129288087ec9129f
RUN apk upgrade --no-cache && npm install --global npm@12.2.3
WORKDIR /opt/bruno
COPY backend/tests/bruno-runner/package*.json ./
RUN npm ci --omit=dev --ignore-scripts --no-fund --no-audit \
    && (npm audit --omit=dev --audit-level=high --json > npm-audit.json || { cat npm-audit.json; exit 1; }) \
    && npm cache clean --force \
    && rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx
ENV PATH="/opt/bruno/node_modules/.bin:${PATH}"
WORKDIR /collection
COPY backend/tests/bruno/ ./
COPY backend/tests/bruno-runner/run-bruno.cjs /runner/run-bruno.cjs
USER node
ENTRYPOINT ["node", "/runner/run-bruno.cjs"]
