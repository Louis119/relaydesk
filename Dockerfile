FROM python:3.12-slim
WORKDIR /srv
ENV RELAY_CONTAINER=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
ARG PYPI_INDEX=https://pypi.org/simple
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --index-url "$PYPI_INDEX" --only-binary=:all: --require-hashes -r requirements.txt
COPY relay ./relay
COPY examples ./examples
COPY extensions ./extensions
COPY web ./web
USER 10001:10001
ENTRYPOINT ["python","-m","relay"]
CMD ["web"]
