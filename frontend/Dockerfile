# ---- build the static Expo web bundle -------------------------------------
FROM node:22-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# Empty by default: the browser then talks to the same origin, and nginx proxies
# /api to the backend container. Override with
#   --build-arg EXPO_PUBLIC_API_URL=http://my-host:8000
ARG EXPO_PUBLIC_API_URL=""
ENV EXPO_PUBLIC_API_URL=$EXPO_PUBLIC_API_URL

# Exports the bundle, then has Workbox generate the service worker that lets
# the installed web app start with no connection (see workbox-config.js).
RUN npm run build:web

# ---- serve ----------------------------------------------------------------
FROM nginx:1.27-alpine AS runtime

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
