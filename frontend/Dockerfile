# Etapa de compilación
FROM node:20.19.0-alpine AS build

WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .

ARG VITE_API_URL=http://localhost:8000/api/v1
ENV VITE_API_URL=${VITE_API_URL}

RUN npm run build

# Etapa de servicio
FROM nginx:alpine

# Plantilla: nginx la renderiza y permite configurar connect-src por entorno.
COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html

ENV CSP_CONNECT_SRC=http://localhost:8000

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
