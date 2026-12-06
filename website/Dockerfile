FROM python:3.12-alpine
WORKDIR /app
COPY . /app/
RUN adduser -D -u 10001 app && chown -R app:app /app
USER app
EXPOSE 8080
CMD ["python", "server.py"]
