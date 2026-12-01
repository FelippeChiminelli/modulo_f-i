#!/bin/sh
set -eu

: "${API_FI_URL:?defina API_FI_URL}"
: "${INTERNO_TOKEN:?defina INTERNO_TOKEN}"

CHAVE_HOST=/etc/ssh/chaves_host/ssh_host_ed25519_key
if [ ! -f "$CHAVE_HOST" ]; then
  mkdir -p /etc/ssh/chaves_host
  ssh-keygen -q -t ed25519 -N "" -f "$CHAVE_HOST"
fi
echo "Fingerprint do gateway: $(ssh-keygen -lf "$CHAVE_HOST.pub" | awk '{print $2}')"

# O sshd não repassa variáveis de ambiente ao AuthorizedKeysCommand.
umask 027
printf 'API_FI_URL=%s\nINTERNO_TOKEN=%s\n' "$API_FI_URL" "$INTERNO_TOKEN" > /etc/ssh/fi_interno.env
chgrp nobody /etc/ssh/fi_interno.env

exec /usr/sbin/sshd -D -e
