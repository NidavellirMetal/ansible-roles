FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3=3.14.3-0ubuntu2 \
        sudo=1.9.17p2-1ubuntu3.4 \
        ca-certificates=20261130ubuntu0.26.04.1 \
        curl=8.18.0-1ubuntu2.9 \
    && rm -rf /var/lib/apt/lists/*
