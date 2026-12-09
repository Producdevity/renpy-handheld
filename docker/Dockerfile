# Build environment for the engine modules: the CPython and Cython versions
# renpy-build pins for the targeted Ren'Py release, on glibc 2.31.
ARG PYTHON_IMAGE=python:3.9.10-slim-bullseye
FROM ${PYTHON_IMAGE}

# Bullseye left the main mirrors; archive.debian.org keeps the image buildable.
RUN printf 'deb http://archive.debian.org/debian bullseye main\ndeb http://archive.debian.org/debian-security bullseye-security main\n' > /etc/apt/sources.list

ARG CYTHON_VERSION
RUN apt-get update \
    && apt-get install -y --no-install-recommends g++ make libc6-dev libsdl2-dev libwebp-dev \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir "Cython==${CYTHON_VERSION}"
