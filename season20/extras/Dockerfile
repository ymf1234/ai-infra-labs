FROM docker.io/library/python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /lab
COPY qlab.py test_qlab.py methods.py test_methods.py ./
USER 65534:65534
CMD ["python", "-B", "qlab.py"]
