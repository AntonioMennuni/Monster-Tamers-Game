# Five isolated MySQL containers reuse this hardened image while keeping separate data and networks.
FROM mysql:26.10.0.1@sha256:93c94e990e630c23f5ad4858b2c0484db7679c931b5cde924783c0cdc312223e AS patched
# Install base-image security updates and remove unnecessary shell tooling.
USER root
RUN microdnf remove -y mysql-shell && microdnf update -y && microdnf clean all \
    && rm -f /usr/local/bin/gosu
# Ship only the patched filesystem. The original layers contain the removed
# gosu binary, which is unnecessary because the server starts as mysql.
FROM scratch
COPY --from=patched / /
USER mysql
VOLUME ["/var/lib/mysql"]
EXPOSE 3306 33060
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["mysqld"]
