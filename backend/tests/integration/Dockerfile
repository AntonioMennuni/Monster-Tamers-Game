# The integration fixture preparer uses only Python's standard library for HTTPS requests.
FROM python:3.15-alpine@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b
RUN apk upgrade --no-cache
WORKDIR /app
COPY prepare.py .
# Flask, MySQL drivers, and application packages are unnecessary in this utility image.
RUN addgroup -S app && adduser -S -G app app
USER app
ENTRYPOINT ["python", "-B", "prepare.py"]
