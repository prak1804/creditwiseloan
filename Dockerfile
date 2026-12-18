# CreditWise web application (Django + Gunicorn + trained ML pipeline)
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLCONFIGDIR=/tmp/matplotlib

WORKDIR /app

# libgomp (OpenMP) is needed by XGBoost at runtime. SKIP_APT=1 is only for build environments
# without access to Debian mirrors; the image then relies on a libgomp bundled by scikit-learn's wheel.
ARG SKIP_APT=0
RUN if [ "$SKIP_APT" != "1" ]; then apt-get update && apt-get install -y --no-install-recommends libgomp1 && apt-get clean && rm -rf /var/lib/apt/lists/*; fi

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY manage.py ./
COPY creditwise ./creditwise
COPY apps ./apps
COPY ml ./ml
COPY templates ./templates
COPY static ./static
COPY data/raw ./data/raw
COPY docker/entrypoint.sh /entrypoint.sh

# Collect static files at build time (no secrets needed for this step)
RUN chmod +x /entrypoint.sh \
 && DJANGO_ALLOW_INSECURE_KEY=1 python manage.py collectstatic --noinput \
 && useradd --create-home --uid 1000 creditwise \
 && chown -R creditwise:creditwise /app

USER creditwise
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health/' % os.environ.get('PORT','8000'), timeout=4)" || exit 1

ENTRYPOINT ["/entrypoint.sh"]
CMD ["web"]
