FROM node:20-alpine AS build
WORKDIR /app
COPY package.json ./
RUN npm install --no-audit --no-fund
COPY tsconfig.json tsconfig.app.json tsconfig.node.json vite.config.ts ./
COPY tailwind.config.js postcss.config.js index.html ./
COPY public ./public
COPY src ./src
ARG VITE_API_BASE_URL
ARG VITE_JELLYFIN_WEB_URL
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
ENV VITE_JELLYFIN_WEB_URL=$VITE_JELLYFIN_WEB_URL
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
