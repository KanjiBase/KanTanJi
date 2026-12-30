# ---- sources and dependencies ---------------------------------------------
FROM node:22-alpine AS source

WORKDIR /app

COPY package.json package-lock.json ./
# Kept between builds: a changed lockfile downloads only new packages, and a build that
# timed out on a slow network goes on from what it already had.
RUN --mount=type=cache,id=npm,target=/root/.npm npm ci --prefer-offline

COPY . .

# ---- development server with hot reload (docker-compose.dev.yml) ----------
FROM source AS dev

EXPOSE 8081

CMD ["npx", "expo", "start", "--web", "--port", "8081"]

# ---- build the static Expo web bundle -------------------------------------
FROM source AS build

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
