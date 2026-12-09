# Image for the one-shot test-account preparer used by the Locust load environment.
FROM python:3.12.16-alpine3.24@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89
# Apply Alpine package security updates before adding the test utility.
RUN apk upgrade --no-cache
# Keep the script and its output paths under the application directory.
WORKDIR /app
# Copy only the account-preparation utility into this small image.
COPY prepare_players.py .
# Create the fixture directory and grant write access to the non-root test user.
RUN addgroup -S app \
    && adduser -S -G app app \
    && mkdir -p /fixtures \
    && chown app:app /fixtures
USER app
# Run the preparer as a one-shot container process.
ENTRYPOINT ["python", "-B", "prepare_players.py"]
