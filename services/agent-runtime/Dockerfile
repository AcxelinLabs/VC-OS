FROM python:3.12-slim
WORKDIR /app
COPY shared/ ./shared/
# F19 model catalog + routing policy (shared/llm/catalog.py reads <app>/config/llm)
COPY config/ ./config/
COPY services/agent-runtime/ ./service/
RUN pip install --no-cache-dir -e ./shared/ -e ./service/
WORKDIR /app/service
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
