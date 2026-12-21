FROM python:3.12-slim
WORKDIR /app
COPY adaptive_safety.py .
ENTRYPOINT ["python", "adaptive_safety.py"]
