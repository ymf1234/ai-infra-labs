FROM python:3.12-slim
WORKDIR /lesson
COPY client.py engine.py gateway.py net.py providers.py test_gateway.py ./
USER 65534:65534
CMD ["python", "-B", "gateway.py", "demo"]
