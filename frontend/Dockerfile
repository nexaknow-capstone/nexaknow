# Stage 1: build the React app
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# Stage 2: serve it with nginx, running as a non-root user on port 8080
FROM nginxinc/nginx-unprivileged:stable-alpine
# Apply Alpine security fixes released after the base image was built
# (base image ধরার পরে বের হওয়া security fix বসাও), then drop back to the nginx user
USER 0
RUN apk upgrade --no-cache
USER 101
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
