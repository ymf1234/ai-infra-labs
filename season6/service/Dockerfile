FROM docker.io/library/python:3.12-slim@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd
WORKDIR /srv
COPY server.py replay.py ./
USER 10001:10001
EXPOSE 8080
CMD ["python", "-B", "-u", "server.py", "--host", "0.0.0.0"]
