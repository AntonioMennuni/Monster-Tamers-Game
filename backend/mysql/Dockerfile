# Five isolated MySQL containers reuse this hardened image while keeping separate data and networks.
FROM mysql:26.10.0.1@sha256:93c94e990e630c23f5ad4858b2c0484db7679c931b5cde924783c0cdc312223e
# Install base-image security updates and remove unnecessary shell tooling.
USER root
RUN microdnf remove -y mysql-shell && microdnf update -y && microdnf clean all \
    && rm -f /usr/local/bin/gosu
# The entrypoint performs required initialization; the database server itself runs as mysql.
USER mysql
