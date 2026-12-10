FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && python -m playwright install --with-deps chromium && useradd -u 10001 -m pricewatch && mkdir /data && chown pricewatch /data
COPY app.py .
USER pricewatch
EXPOSE 8080
CMD ["python","app.py"]
