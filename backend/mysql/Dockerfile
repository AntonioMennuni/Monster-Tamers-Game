# Cinque container separati usano la stessa immagine aggiornata, con dati e reti propri.
FROM mysql:8.4.13@sha256:a81d043930e51745522bd5c430961cf8286f0a23f0a9a2a6e0108f7ea71b0902
USER root
RUN microdnf remove -y mysql-shell && microdnf update -y && microdnf clean all \
    && rm -f /usr/local/bin/gosu
# Gosu serve soltanto al bootstrap da root; il server parte direttamente come mysql.
USER mysql
