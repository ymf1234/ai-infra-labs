FROM docker.io/library/python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /lab
COPY relay.py test_relay.py ./
USER 65534:65534
CMD ["python","-B","relay.py"]
