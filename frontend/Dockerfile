# Apache serves the static frontend independently from the backend Compose stack.
FROM httpd:2.4.71-alpine3.24

# Use an unprivileged port and prepare Apache's writable runtime directory
# before dropping privileges. Static files remain readable by daemon.
RUN apk upgrade --no-cache \
    && sed -i 's/^Listen 80$/Listen 8080 https/' /usr/local/apache2/conf/httpd.conf \
    && sed -i 's/^#LoadModule ssl_module/LoadModule ssl_module/' /usr/local/apache2/conf/httpd.conf \
    && sed -i 's/^#LoadModule headers_module/LoadModule headers_module/' /usr/local/apache2/conf/httpd.conf \
    && printf '\nInclude conf/extra/monster-tamers-ssl.conf\n' >> /usr/local/apache2/conf/httpd.conf \
    && mkdir -p /run/secrets \
    && chown daemon:daemon /usr/local/apache2/logs

# Install only the files used by the current demo UI in Apache's document root.
COPY index.html game.html styles.css club-cards.css club-theme.css api-client.js gameplay.js auth.js /usr/local/apache2/htdocs/
COPY assets/ /usr/local/apache2/htdocs/assets/
COPY monster-tamers-ssl.conf /usr/local/apache2/conf/extra/monster-tamers-ssl.conf

# The Apache master process and its workers all run as the unprivileged user.
USER daemon

# Apache listens on an unprivileged port inside this standalone container.
EXPOSE 8080
