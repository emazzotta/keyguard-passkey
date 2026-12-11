FROM python:3.15.3-alpine3.24@sha256:6947c3eacf26112c4cfe9197abade4e09c985bf27213f8be46a86e0c7a51a71e

ENV PYTHONPATH=/opt/keyguard-passkey \
    PYTHONSAFEPATH=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    KEYGUARD_PASSKEY_BIND=0.0.0.0 \
    KEYGUARD_PASSKEY_PORT=8080 \
    KEYGUARD_PASSKEY_STORE=/store

COPY LICENSE /opt/keyguard-passkey/
COPY keyguard_passkey /opt/keyguard-passkey/keyguard_passkey

USER 1001:1001
WORKDIR /store
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --start-interval=1s \
    CMD wget -q -O /dev/null "http://127.0.0.1:${KEYGUARD_PASSKEY_PORT}/healthz"

ENTRYPOINT ["python", "-m", "keyguard_passkey"]
CMD ["serve"]
