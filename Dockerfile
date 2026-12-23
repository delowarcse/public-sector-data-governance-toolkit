# Serves the web app, with the demo catalogue, on port 8501:
#   docker build -t govkit .
#   docker run --rm -p 8501:8501 govkit
# To check your own data, mount a folder with your project and pass a command:
#   docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/work" -w /work govkit govkit run --config govkit.yaml
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
# The wheel bundles the demo catalogue, the samples and the templates, so they
# are copied before the install.
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY examples ./examples
COPY data/sample ./data/sample
COPY templates ./templates
RUN pip install ".[app]"

# Run as an unprivileged user. The app lays out the demo in a temporary folder,
# which any user can write to, so `--user` works too.
RUN useradd --create-home --uid 1000 govkit
USER govkit

EXPOSE 8501
# Inside a container the app must listen beyond localhost for -p to reach it.
CMD ["govkit", "app", "--address", "0.0.0.0", "--headless"]
