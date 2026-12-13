# The integration fixture preparer uses only Python's standard library for HTTPS requests.
FROM python:3.12-alpine@sha256:bc21b0346f531d55bcf3759f1f03df668fa0f0ba6bb1f5fa50f395f9dd680ea7
RUN apk upgrade --no-cache
WORKDIR /app
COPY prepare.py .
# Flask, MySQL drivers, and application packages are unnecessary in this utility image.
RUN addgroup -S app && adduser -S -G app app
USER app
ENTRYPOINT ["python", "-B", "prepare.py"]
