# Build the React app with Node, then serve it with unprivileged nginx (runs as non-root).
# Base images pinned to exact tags (D67).
FROM node:24.22.0-alpine3.24 AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY tsconfig.json vite.config.ts index.html ./
COPY public ./public
COPY src ./src
# The Docker build talks to the FastAPI backend; npm run dev and the tests use demo data.
ARG VITE_DATA_MODE=live
ENV VITE_DATA_MODE=${VITE_DATA_MODE}
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.30.6-alpine3.24
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080 8443
