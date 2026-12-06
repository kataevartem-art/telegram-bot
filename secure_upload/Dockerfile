FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt \
    && useradd --system --uid 10001 --create-home upload
COPY server.py tokens.py entrypoint.py /app/
RUN mkdir -p /data && chown upload:upload /data
EXPOSE 8080
CMD ["python", "entrypoint.py"]
