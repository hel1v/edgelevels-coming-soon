FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY server.py /app/
COPY index.html robots.txt og-image.png favicon.ico favicon.svg favicon-*.png /app/public/
CMD ["python", "server.py"]
