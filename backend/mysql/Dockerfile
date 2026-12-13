# Five isolated MySQL containers reuse this hardened image while keeping separate data and networks.
FROM mysql:26.10.0.1@sha256:9092489f49fb59c4ba6c1425c6a59f71f864f24bf4339a5a26b718adc7a8b343 AS patched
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
