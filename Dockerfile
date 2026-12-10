FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -m pricewatch && mkdir /data && chown pricewatch /data
COPY app.py .
USER pricewatch
EXPOSE 8080
CMD ["python","app.py"]
