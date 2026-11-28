# Cinque container separati usano la stessa immagine aggiornata, con dati e reti propri.
FROM mysql:26.10.0.1@sha256:9092489f49fb59c4ba6c1425c6a59f71f864f24bf4339a5a26b718adc7a8b343
USER root
RUN microdnf remove -y mysql-shell && microdnf update -y && microdnf clean all \
    && rm -f /usr/local/bin/gosu
# Gosu serve soltanto al bootstrap da root; il server parte direttamente come mysql.
USER mysql
