# Optional when Docker Hub is slow. APT still verifies the Debian repository signature.
FROM python:3.12-slim
RUN set -eu; . /etc/os-release; test "$VERSION_CODENAME" = trixie; \
    sed -i 's|http://deb.debian.org/debian|https://mirrors.aliyun.com/debian|g' /etc/apt/sources.list.d/debian.sources; \
    mkdir -p /etc/postgresql-common; echo 'create_main_cluster = false' > /etc/postgresql-common/createcluster.conf; \
    apt-get -o Acquire::Retries=3 update; \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends -o Dpkg::Options::=--force-confold postgresql-17; \
    rm -rf /var/lib/apt/lists/*; \
    mkdir -p /var/lib/postgresql/data; chown postgres:postgres /var/lib/postgresql/data
ENV PATH="/usr/lib/postgresql/17/bin:$PATH" PGDATA=/var/lib/postgresql/data/pgdata
COPY start.sh /usr/local/bin/start.sh
USER postgres
STOPSIGNAL SIGINT
CMD ["sh","/usr/local/bin/start.sh"]
