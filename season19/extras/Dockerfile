FROM docker.io/library/python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /lab
COPY museum.py test_museum.py ./
USER 65534:65534
CMD ["python", "-B", "museum.py"]
