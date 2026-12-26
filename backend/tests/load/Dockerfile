# Image for the one-shot test-account preparer used by the Locust load environment.
FROM python:3.15-alpine@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b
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
