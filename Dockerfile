FROM node:24-alpine AS adb
WORKDIR /adb
COPY adb/package.json adb/package-lock.json ./
RUN npm ci --ignore-scripts
COPY adb/adb.js ./
RUN npm run build && cp node_modules/@yume-chan/adb/LICENSE out/adb.LICENSE.txt

FROM nginx:1.29-alpine
# With this set, the image's own start script fills in the resolver that nginx.conf names.
ENV NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY site /usr/share/nginx/html
COPY --from=adb /adb/out /usr/share/nginx/html/android
EXPOSE 8080
