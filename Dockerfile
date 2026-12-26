FROM python:3.13-slim
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UV_PYTHON_DOWNLOADS=never
RUN pip install --no-cache-dir uv==0.13.12
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-cache
COPY . .
RUN useradd --uid 1000 app && install -d -o app out
USER app
CMD ["python", "-m", "http.server", "8080", "-d", "docs"]
