FROM python:3.12-slim
WORKDIR /opt/qinghe
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
COPY pipeline.py test_pipeline.py incoming.jsonl holdout.jsonl ./
USER 65534:65534
RUN python -B -m unittest -q
WORKDIR /tmp
ENTRYPOINT ["python", "-B", "/opt/qinghe/pipeline.py"]
CMD ["demo"]
