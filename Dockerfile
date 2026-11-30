# Hosted prototype (app/prototype.py). Vercel builds this file and routes all traffic to it.
FROM python:3.13-slim
WORKDIR /app
COPY requirements-app.txt .
RUN pip install --no-cache-dir -r requirements-app.txt
COPY .streamlit .streamlit
COPY app app
COPY cov cov
COPY datagen datagen
COPY config config
COPY data data
COPY demo_files demo_files
COPY recorded_runs recorded_runs
ENV COV_WORKSPACE=/tmp/prototype PYTHONUNBUFFERED=1
EXPOSE 80
CMD streamlit run app/prototype.py --server.port=${PORT:-80} --server.address=0.0.0.0 --server.headless=true \
    --server.enableCORS=false --server.enableXsrfProtection=false --browser.gatherUsageStats=false
