FROM python:3.13-slim
WORKDIR /app
COPY desk.py client.py tools_stdio.py test_*.py ./
USER 65534:65534
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["python", "-B", "desk.py", "demo"]
