FROM python:3.12-slim
WORKDIR /srv
COPY server/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY server server
RUN useradd --system gateway
USER gateway
ENV PYTHONUNBUFFERED=1
# When it is told to stop, it takes no new requests and gives the open answers up to 60 seconds to finish.
CMD ["uvicorn", "server.main:from_environment", "--factory", "--host", "0.0.0.0", "--port", "8000", \
     "--no-access-log", "--timeout-graceful-shutdown", "60"]
