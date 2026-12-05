FROM kalilinux/kali-rolling
# The attack toolbox for the lab: sqlmap, nikto and wapiti from Kali's own package repository, plus curl for hand made requests.
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends sqlmap nikto wapiti curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*
