FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY configs ./configs
COPY prompts ./prompts
COPY data/reports.csv ./data/reports.csv
COPY artifacts/models ./artifacts/models
ENV MIZANIA_HOME=/app MIZANIA_DATA=/data PYTHONUNBUFFERED=1
RUN useradd --create-home app && mkdir -p /data && chown -R app /app /data
USER app
VOLUME /data
EXPOSE 8000
CMD ["mizania", "serve", "--host", "0.0.0.0"]
