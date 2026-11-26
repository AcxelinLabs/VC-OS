FROM python:3.12-slim
# F07 PDF export: DejaVu Sans covers non-Latin scripts (design D-3)
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY shared/ ./shared/
# F19 model catalog + routing policy (shared/llm/catalog.py reads <app>/config/llm)
COPY config/ ./config/
COPY services/memo/ ./service/
RUN pip install --no-cache-dir -e ./shared/ -e ./service/
WORKDIR /app/service
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
