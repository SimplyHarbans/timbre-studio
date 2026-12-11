FROM python:3.12-slim
WORKDIR /pilot
COPY pilot.py pilot_server.py ./
COPY fixtures/requests.json fixtures/decisions.json ./fixtures/
COPY studio-lab/app.py studio-lab/studio.py studio-lab/index.html ./studio-lab/
COPY policy-lab/benchmark.py policy-lab/policies.json ./policy-lab/
COPY interpret-lab/grade.py ./interpret-lab/
COPY routing/__init__.py routing/train.json ./routing/
# Keep the allowlisted runtime files readable even from owner-only extractions.
RUN chmod -R a=rX /pilot
USER 10001:10001
ENTRYPOINT ["python", "-B", "pilot.py"]
