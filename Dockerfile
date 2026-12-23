FROM python:3-slim

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY static/ ./static/
COPY tests/ ./tests/
COPY official_art/ ./official_art/

RUN mkdir -p /app/data

EXPOSE 8097
CMD ["python", "heroes.py"]
