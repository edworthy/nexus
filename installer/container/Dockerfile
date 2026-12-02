# The host can be Ubuntu 26.04. The ISO tooling deliberately runs on Debian 13.
# This image is a build environment, NOT the target live/installed operating system.
FROM debian:trixie
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    live-build debootstrap xorriso squashfs-tools \
    syslinux-common syslinux-utils isolinux grub-pc-bin grub-efi-amd64-bin \
    mtools dosfstools dpkg-dev ca-certificates \
    apt-utils cpio wget curl gnupg git rsync \
    file bzip2 xz-utils python3 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /nexus-src
