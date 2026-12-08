# AT9 v2 : image de la CNF slice-api (construite sur la VM 6g, importee dans containerd de k3s)
FROM python:3.11-alpine
RUN adduser -D -u 10001 cnf
WORKDIR /app
COPY cnf_slice_api.py /app/
USER 10001
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=2s CMD wget -qO- http://127.0.0.1:8080/health || exit 1
ENTRYPOINT ["python3", "-u", "/app/cnf_slice_api.py"]
