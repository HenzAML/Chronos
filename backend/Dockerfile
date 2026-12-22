FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Create or update the tables, then serve. One worker: the solver already uses every
# core. Long timeout: a solve can take a minute.
CMD ["sh", "-c", "flask --app wsgi db upgrade && gunicorn -w 1 --threads 8 -b 0.0.0.0:5001 --timeout 300 wsgi:app"]
