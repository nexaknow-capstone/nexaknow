# Stage 1: build the React app
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Clerk publishable key is baked in at build time (public, not a secret).
# Fail the build if it is missing, instead of shipping a blank page.
ARG VITE_CLERK_PUBLISHABLE_KEY
ENV VITE_CLERK_PUBLISHABLE_KEY=$VITE_CLERK_PUBLISHABLE_KEY
RUN test -n "$VITE_CLERK_PUBLISHABLE_KEY" || (echo "VITE_CLERK_PUBLISHABLE_KEY missing" && exit 1)
RUN npm run build

# Stage 2: serve it with nginx, running as a non-root user on port 8080
FROM nginxinc/nginx-unprivileged:stable-alpine
# Apply Alpine security fixes released after the base image was built
# (base image ধরার পরে বের হওয়া security fix বসাও), then drop back to the nginx user
USER 0
# Bump this date to pull the latest Alpine security fixes (forces a fresh apk upgrade)
ARG SECURITY_UPDATES_DATE=2026-11-29
# The base image pins nginx.org's nginx 1.30.6 (vulnerable) through four unused
# dynamic modules; replace them with Alpine's patched nginx package
RUN apk upgrade --no-cache \
    && apk del --no-cache nginx-module-geoip nginx-module-image-filter nginx-module-njs nginx-module-xslt \
    && apk add --no-cache 'nginx>=1.30.8' \
    && rm -f /etc/nginx/nginx.conf.apk-new
USER 101
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
