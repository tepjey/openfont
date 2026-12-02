FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=5000 \
    DATA_DIR=/data \
    OPEN_BROWSER=false

WORKDIR /app

# Headless OpenCV: same API, no GUI libraries needed in the container.
COPY requirements.txt .
RUN sed 's/^opencv-python/opencv-python-headless/' requirements.txt > /tmp/req.txt \
 && pip install --no-cache-dir -r /tmp/req.txt

COPY app.py ./
COPY openfont ./openfont
COPY static ./static

RUN useradd --create-home --uid 1000 openfont \
 && mkdir -p /data && chown openfont:openfont /data
USER openfont
VOLUME ["/data"]
EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/settings', timeout=4)"

CMD ["python", "app.py"]
