# 卜卦 Web：单容器 = 静态资源 + 同源 LLM 代理（见 doc/adr/0006-web-dual-byok-modes.md）
#
# 构建：docker build -t bugua-web .
# 运行：docker run -p 8080:8080 -e BUGUA_API_KEY=sk-xxx bugua-web

# ---------- 构建阶段 ----------
FROM node:22-alpine AS build
WORKDIR /src

# 依赖先装，利用层缓存
COPY web/package.json web/package-lock.json ./web/
RUN cd web && npm ci --no-audit --no-fund

# 数据在仓库根 data/，web 通过 @data 别名引用，故必须一起拷入
COPY data/ ./data/
COPY web/ ./web/
RUN cd web && npm run build

# ---------- 运行阶段 ----------
FROM node:22-alpine
LABEL org.opencontainers.image.title="bugua web" \
      org.opencontainers.image.description="周易经传、注疏、字音与两种参与式占筮，含同源 BYOK 代理" \
      org.opencontainers.image.licenses="MIT"

ENV NODE_ENV=production \
    PORT=8080 \
    HOST=0.0.0.0 \
    STATIC_DIR=/app/dist

WORKDIR /app
COPY --from=build /src/web/dist ./dist
COPY server/server.mjs ./server.mjs

# 不用 root 跑；node 镜像自带 node 用户
USER node

EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:8080/api/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"

CMD ["node", "server.mjs"]
