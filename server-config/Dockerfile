# =====================================================
# PSW 服务镜像构建
# =====================================================
#
# 构建：docker build -t harbor.nnkcy.com/library/psw:latest -f Dockerfile ..
# 推送：docker push harbor.nnkcy.com/library/psw:latest
#
# 运行（用 docker-compose.yml）：详见同级目录 README.md
# =====================================================

# ---------- 构建阶段 ----------
FROM harbor.nnkcy.com/open-library/python:3.10-slim AS builder

WORKDIR /build

# 先装依赖（利用 Docker 层缓存：依赖变化频率低于代码）
COPY requirements.txt .
RUN pip install --no-cache-dir \
        --timeout=120 \
        --retries=5 \
        -i https://mirrors.aliyun.com/pypi/simple/ \
        -r requirements.txt \
    && pip install --no-cache-dir \
        --timeout=120 \
        --retries=5 \
        -i https://mirrors.aliyun.com/pypi/simple/ \
        "mcp>=1.0.0,<2.0.0"

# 复制源码（src 在 docker build 的 build context 下，路径：../src）
# 注意：build context 应为 psw-main/ 目录
COPY src/ src/

# ---------- 运行阶段 ----------
FROM harbor.nnkcy.com/open-library/python:3.10-slim

WORKDIR /app

# 系统依赖（健康检查 + curl 用于探测）
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# 从构建阶段复制已安装的依赖与源码
COPY --from=builder /usr/local/lib/python3.10/site-packages /usr/local/lib/python3.10/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY --from=builder /build/src ./src

# 创建非 root 用户运行应用
RUN useradd --create-home --shell /bin/bash psw \
    && chown -R psw:psw /app
USER psw

EXPOSE 8000

# 健康检查（与 docker-compose.yml 中一致）
# 注意：/health 挂在 app 根，不在 /api/v1/ 下；容器内访问永远不带 ROOT_PATH 前缀
# （ROOT_PATH 仅用于反向代理场景的 OpenAPI 文档展示，不影响路由匹配）
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=5 \
    CMD curl -f http://localhost:8000/health || exit 1

# 启动 uvicorn
# 注意：--app-dir src 让 "psw.main:app" 能被解析
CMD ["uvicorn", "psw.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "src"]