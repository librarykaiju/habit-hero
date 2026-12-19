FROM python:3-slim

WORKDIR /app
COPY heroes.py import_dashboard.py ./
COPY static/ ./static/
COPY tests/ ./tests/

RUN mkdir -p /app/data

EXPOSE 8097
CMD ["python", "heroes.py"]
