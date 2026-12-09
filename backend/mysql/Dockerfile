# Five isolated MySQL containers reuse this hardened image while keeping separate data and networks.
FROM mysql:26.10.0.1@sha256:9092489f49fb59c4ba6c1425c6a59f71f864f24bf4339a5a26b718adc7a8b343
# Install base-image security updates and remove unnecessary shell tooling.
USER root
RUN microdnf remove -y mysql-shell && microdnf update -y && microdnf clean all \
    && rm -f /usr/local/bin/gosu
# The entrypoint performs required initialization; the database server itself runs as mysql.
USER mysql
