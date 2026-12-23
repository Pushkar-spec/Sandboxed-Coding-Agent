
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

WORKDIR /workspace

RUN pip install --no-cache-dir \
    pytest \
    requests \
    beautifulsoup4 \
    lxml \
    pandas \
    matplotlib \
    numpy

RUN groupadd --gid 10001 sandbox \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin sandbox \
    && chown -R sandbox:sandbox /workspace

USER 10001:10001

CMD ["python", "--version"]
