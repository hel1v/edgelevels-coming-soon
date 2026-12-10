FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY index.html robots.txt favicon.ico favicon.svg favicon-*.png /srv/
