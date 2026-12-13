# Build a standalone static-site image; it is run separately from the backend Compose stack.
FROM httpd:2.4-alpine@sha256:d56f7c9ec6781bb0b96170115dab2dc88bebfa6e24122594622af19877fc3175

# Upgrade Alpine packages, switch Apache to an unprivileged listening port, and enable
# the modules and virtual host needed for HTTPS. Prepare only Apache's runtime log
# directory for its daemon account; static files remain readable after privilege drop.
RUN apk upgrade --no-cache \
    && sed -i 's/^Listen 80$/Listen 8080 https/' /usr/local/apache2/conf/httpd.conf \
    && sed -i 's/^#LoadModule ssl_module/LoadModule ssl_module/' /usr/local/apache2/conf/httpd.conf \
    && sed -i 's/^#LoadModule headers_module/LoadModule headers_module/' /usr/local/apache2/conf/httpd.conf \
    && printf '\nInclude conf/extra/monster-tamers-ssl.conf\n' >> /usr/local/apache2/conf/httpd.conf \
    && mkdir -p /run/secrets \
    && chown daemon:daemon /usr/local/apache2/logs

# Copy the two HTML pages, their styles and scripts, and bundled public assets into
# Apache's document root. The TLS virtual-host configuration is installed separately.
COPY index.html game.html styles.css club-cards.css club-theme.css api-client.js gameplay.js auth.js /usr/local/apache2/htdocs/
COPY assets/ /usr/local/apache2/htdocs/assets/
COPY monster-tamers-ssl.conf /usr/local/apache2/conf/extra/monster-tamers-ssl.conf

# Run Apache's master process and workers as the image's unprivileged daemon account.
USER daemon

# Document the container port; publishing it to the host is configured with docker run.
EXPOSE 8080
