FROM docker.io/library/python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /lab
COPY counter.py demo.py test_counter.py ./
USER 65534:65534
RUN python -m unittest -v
CMD ["python","demo.py"]
