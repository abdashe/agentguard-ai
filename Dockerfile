FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 AGENTGUARD_DB=/var/lib/agentguard/agentguard.sqlite3
WORKDIR /srv/agentguard
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt && pip check
RUN useradd --system --uid 10001 --create-home agentguard && install -d -o agentguard /var/lib/agentguard
COPY app app/
COPY agent agent/
COPY security security/
COPY tools/ticket_tools.py tools/
COPY ml/features.py ml/injection_detector.py ml/trusted_model.sha256 ml/evaluation.json ml/
COPY models/injection_detector.joblib models/
COPY dashboard/index.html dashboard/
COPY dashboard/assets dashboard/assets/
USER agentguard
RUN python -c "from app.main import app, start_detector; assert start_detector()"
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 CMD ["python","-c","import json,urllib.request; s=json.load(urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=4)); assert s['database']=='ok' and s['detector']=='ready'"]
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers"]
