FROM python:3-slim

WORKDIR /app
COPY *.py ./
COPY static/ ./static/
COPY tests/ ./tests/
COPY official_art/ ./official_art/

RUN mkdir -p /app/data

EXPOSE 8097
CMD ["python", "heroes.py"]
