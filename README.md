# Anime RSS Downloader for Jellyfin

[English](./README.en.md) | 简体中文

一个自部署的 B/S 应用：从 Mikan 兼容源发现新番发布、预览字幕组与解析器的匹配结果、把选中的种子发到 qBittorrent 兼容客户端，并在下载完成后按 Jellyfin 友好的目录结构导入媒体库。

## 技术栈

- **后端**：FastAPI + SQLite + qBittorrent Web API 集成。
- **前端**：React 单页应用（Vite 构建）。
- **部署**：Docker Compose，面向 Linux/NAS 环境。单容器跑 FastAPI，同时提供 API 接口和编译后的前端静态资源。

## 本地开发

复制示例环境变量，按需修改路径与密钥：

```bash
cp .env.example .env
```

开发阶段前后端可独立运行。Docker Compose 主要用于两边都能构建后的冒烟测试：

```bash
docker compose up --build
```

Docker Compose 默认暴露三个端口：

- UI 与 API 入口：`http://localhost:8810`（FastAPI 同时服务 `/api/*` 与编译后的 React SPA）。
- qBittorrent WebUI：`http://localhost:8811`（qBittorrent Enhanced Edition，镜像 `ddsderek/qbittorrentee`）。
- Jellyfin：`http://localhost:8812`。
- 通过 `APP_PORT`、`QB_PORT`、`JELLYFIN_PORT` 改主机端口（BT 监听端口：`BT_PORT`）。
- 生产 Docker 运行时不含 Nginx。

> **首次登录 qBittorrent。** 较新版本的 qBittorrent 在首次启动时会生成随机临时 WebUI 密码，而不是 `admin`/`adminadmin`。
> 用 `docker compose logs qbittorrent | grep -i password` 从日志里读出临时密码，登录后把 WebUI 密码改成和 `.env` 里的 `QB_PASSWORD`
> 一致（默认 `adminadmin`），这样后端的自动下载才能通过认证。

### 存储与自动下载（不保种）

三个容器都把同一个宿主目录（`MEDIA_ROOT`，默认 `/media`，改成你自己的媒体目录）挂载到 `/media`，路径因此对齐：

- qBittorrent 把种子下载到暂存目录（`STAGING_PATH`，默认 `/media/Temp/anime-rss`）。
- 种子完成后，后端会把剧集**移动 + 重命名**到 Jellyfin 媒体库（`JELLYFIN_LIBRARY_PATH`，默认 `/media/Anime`），然后删除种子，
  因此不做保种。这里用「移动」而不是硬链接，是因为 VMware 共享目录无法硬链接。
- 自动下载是按订阅开关的：开启订阅**并且**打开该订阅的「自动下载」开关。新建/启用订阅会立即触发一次扫描；后台调度器也会按
  `POLLING_INTERVAL_SECONDS`（默认 900 秒）兜底轮询。设 `AUTO_DOWNLOAD_ENABLED=false` 全局关闭。`POST /api/auto-download/run` 可手动触发一次调度周期。

### 完成事件驱动（qBittorrent → 后端 webhook）

为了让完成的种子被立即导入（无轮询延迟、最小保种窗口），qBittorrent 在下载完成的瞬间回调后端：

1. 钩子脚本位于 `scripts/qb-on-complete.sh`；把它复制到 qB 配置卷，作为 `/data/on-complete.sh`，并 `chmod +x`。
2. 在 qBittorrent 里（WebUI 选项 → 下载，或通过 API），把"种子完成时运行外部程序"设为：
   `/bin/sh /data/on-complete.sh "%I"`（`%I` 表示 infohash）。
3. 该脚本向 `/api/auto-download/complete?hash=<infohash>&token=<QB_WEBHOOK_TOKEN>` 发 POST。
   `.env` 里的 `QB_WEBHOOK_TOKEN` 必须在后端和 qBittorrent 容器两边一致——脚本从环境变量读取。
   后端只导入带某个订阅标签的种子，其它一概忽略，因此手动下载不受影响。

## 文件系统安全

默认流程把完成的文件在同一挂载点内移动到媒体库，因此不保种、也无需硬链接。
如果你把媒体库指向另一个文件系统，移动会变成跨设备复制——在挂载无关宿主目录前，请先确认路径与权限。
