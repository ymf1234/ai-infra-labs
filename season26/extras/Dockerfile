FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
WORKDIR /app
COPY lab.py drills.py venue.py monitor.py test_*.py case.json report.html grafana.json prometheus.yml venue.rules.yml venue.rules.test.yml ./
USER 65534:65534
CMD ["python", "-B", "lab.py", "demo"]
