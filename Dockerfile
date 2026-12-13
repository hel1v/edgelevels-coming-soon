FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY requirements.txt /app/
RUN pip install --no-cache-dir -r requirements.txt
COPY . /app/
# Builds the whole site into /app/public. If an analysis file has an error,
# the build stops here and Railway keeps the version that is already live.
RUN python build.py
CMD ["python", "server.py"]
