FROM nginxinc/nginx-unprivileged:stable-alpine

USER root

RUN apk add --no-cache iproute2 iptables musl-utils util-linux \
    && rm -f /etc/nginx/conf.d/default.conf /var/log/nginx/access.log /var/log/nginx/error.log \
    && ln -s /dev/stdout /var/log/nginx/access.log \
    && ln -s /dev/stderr /var/log/nginx/error.log \
    && sed -i 's#^[[:space:]]*error_log .*#error_log stderr notice;#' /etc/nginx/nginx.conf \
    && sed -i 's#^[[:space:]]*access_log .*#    access_log off;#' /etc/nginx/nginx.conf

COPY entrypoint.sh /usr/local/bin/secure-proxy-entrypoint
RUN chmod 0755 /usr/local/bin/secure-proxy-entrypoint

ENTRYPOINT ["/usr/local/bin/secure-proxy-entrypoint"]
CMD ["nginx", "-e", "stderr", "-g", "daemon off;"]
