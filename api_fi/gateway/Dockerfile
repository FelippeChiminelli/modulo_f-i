FROM alpine:3.20

RUN apk add --no-cache openssh-server curl \
    && adduser -D -s /sbin/nologin tunel \
    && sed -i 's/^tunel:!/tunel:*/' /etc/shadow

COPY sshd_config /etc/ssh/sshd_config
COPY chaves_autorizadas.sh /usr/local/bin/chaves_autorizadas.sh
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod 755 /usr/local/bin/chaves_autorizadas.sh /usr/local/bin/entrypoint.sh

EXPOSE 2222

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
