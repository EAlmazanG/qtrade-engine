FROM nginxinc/nginx-unprivileged:1.28-alpine
COPY apps/ops-web/nginx.conf /etc/nginx/nginx.conf
COPY apps/ops-web/index.html apps/ops-web/site.css apps/ops-web/ops.js /usr/share/nginx/html/
COPY apps/research-web/src/app/theme.css apps/research-web/public/market-names.json /usr/share/nginx/html/
ENTRYPOINT ["nginx", "-g", "daemon off;"]
