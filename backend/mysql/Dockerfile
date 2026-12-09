# Five separate containers reuse this hardened image but keep their own data and networks.
FROM mysql:26.10.0.1@sha256:9092489f49fb59c4ba6c1425c6a59f71f864f24bf4339a5a26b718adc7a8b343
USER root
RUN microdnf remove -y mysql-shell && microdnf update -y && microdnf clean all \
    && rm -f /usr/local/bin/gosu
# Remove the root bootstrap helper; the database server runs directly as mysql.
USER mysql
