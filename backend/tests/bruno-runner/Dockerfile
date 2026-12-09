# Overrides pin patched transitive dependencies used by the Bruno runner.
FROM node:26-alpine3.24@sha256:6bd9ab43c0ec0190ca7b2d193906cb8b7edf6e7f4afa43ddeccd6452710bffb5
# Install the patched npm release used to resolve and audit the pinned Bruno dependencies.
RUN apk upgrade --no-cache && npm install --global npm@12.2.3
# Use a separate directory for the Bruno runner's dependency tree.
WORKDIR /opt/bruno
# Copy lock files first so dependency installation can use Docker layer caching.
COPY backend/tests/bruno-runner/package*.json ./
# Install locked production dependencies, audit them, then remove package-manager tooling.
RUN npm ci --omit=dev --ignore-scripts --no-fund --no-audit \
    && (npm audit --omit=dev --audit-level=high --json > npm-audit.json || { cat npm-audit.json; exit 1; }) \
    && npm cache clean --force \
    && rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx
ENV PATH="/opt/bruno/node_modules/.bin:${PATH}"
WORKDIR /collection
# Bundle the Bruno request collection and its small Node.js execution wrapper.
COPY backend/tests/bruno/ ./
COPY backend/tests/bruno-runner/run-bruno.cjs /runner/run-bruno.cjs
# Run as the unprivileged Node image user and start the custom request runner.
USER node
ENTRYPOINT ["node", "/runner/run-bruno.cjs"]
