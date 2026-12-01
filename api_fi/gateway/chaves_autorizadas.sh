#!/bin/sh
# Chamado pelo sshd com o fingerprint da chave apresentada. Sem saída = acesso negado.
. /etc/ssh/fi_interno.env

exec curl -fsS --max-time 5 -G \
  -H "X-Interno-Token: ${INTERNO_TOKEN}" \
  --data-urlencode "fingerprint=$1" \
  "${API_FI_URL}/interno/chaves-autorizadas"
