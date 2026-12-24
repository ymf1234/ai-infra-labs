FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /lab
COPY moe.py test_moe.py ./
USER 65534:65534
CMD ["python", "moe.py", "--workers", "2"]
