# Stage 1: 构建前端
FROM node:18-alpine AS builder

WORKDIR /app

# 复制依赖清单
COPY admin-web/package.json admin-web/package-lock.json* ./

# 安装依赖
RUN npm ci || npm install

# 复制源码并构建
COPY admin-web/ .
RUN npm run build

# Stage 2: Nginx 托管
FROM nginx:alpine

# 复制构建产物
COPY --from=builder /app/dist /usr/share/nginx/html

# 复制 Nginx 配置（从项目根目录）
COPY nginx/default.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
