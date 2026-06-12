FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/

RUN python src/generate_data.py --n 10000 --seed 42

CMD ["python", "src/churn_pipeline.py"]
