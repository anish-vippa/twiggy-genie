FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY web ./web
COPY scripts ./scripts
COPY reports ./reports
ENV TWIGGY_WEB_HOST=0.0.0.0
ENV TWIGGY_AUTO_SEED=1
ENV PORT=8000
EXPOSE 8000
CMD ["python", "-m", "app"]
