FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml ./
COPY evalgate ./evalgate
COPY cli ./cli

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir .

# Golden cases, baseline and thresholds are supplied as mounted files at run
# time. No credentials are baked into this image.
ENTRYPOINT ["python", "-m", "cli.evalgate"]
