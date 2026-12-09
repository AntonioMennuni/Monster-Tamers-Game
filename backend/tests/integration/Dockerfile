# The integration fixture preparer uses only Python's standard library for HTTPS requests.
FROM python:3.12.16-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
RUN apk upgrade --no-cache
WORKDIR /app
COPY prepare.py .
# Flask, MySQL drivers, and application packages are unnecessary in this utility image.
RUN addgroup -S app && adduser -S -G app app
USER app
ENTRYPOINT ["python", "-B", "prepare.py"]
