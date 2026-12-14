# scheduler monitor

在配置上报服务后自动采集工作流执行事件、节点耗时和 GPU 指标。通过时间线定位耗时较长的步骤，并结合显存和利用率变化分析任务异常。

[节点索引](#catalog)　·　[打包说明](PACKAGING.md)　·　[原版说明](#original)

## 使用示例

```mermaid
flowchart LR
    A["配置事件上报地址"] --> B["启动并运行工作流"] --> C["收集各节点耗时"] --> D["对照显存定位瓶颈"]
    style A fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e
    style B fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
    style C fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
    style D fill:#ccfbf1,stroke:#0d9488,color:#134e4a
```

## 安装与定位

接口参考版本 **1.0.6**　·　**1** 个节点　·　部署基线 **Linux x86_64 / Python 3.12 / ComfyUI 0.48.1**

在已配置对应 Registry 的 ComfyUI 环境中，使用以下命令安装指定版本。`--no-deps` 会跳过依赖安装，运行时使用镜像和包内提供的依赖。

```bash
comfy node install scheduler-monitor-offline@1.0.6 --mode local --no-deps --exit-on-fail
```

重启 ComfyUI 后，在画布上双击并搜索 **Scheduler Monitor (Auto)**。导入 API 工作流时，用下表中的 `class_type` 核对节点标识。

<a name="catalog"></a>

## 节点索引

点击节点名查看接线图。蓝色表示必填项，橙色表示可选项，绿色表示输出。`COMBO` 表示下拉选择。端口较多时，图中每组展示前四项，完整顺序见图下方的表格。

| 节点接线图 | 工作流 class_type | 必填 / 可选 | 输出类型 |
|:---|:---|---:|:---|
| [Scheduler Monitor (Auto)](#node-1) | `SchedulerMonitorNode` | 0 / 0 | 执行终点 |

<a name="node-1"></a>

### Scheduler Monitor (Auto)

工作流标识 `SchedulerMonitorNode`　·　菜单 `utils`

```mermaid
flowchart LR
    N["Scheduler Monitor (Auto)"]
    N --> Z["执行终点"]
    style N fill:#ede9fe,stroke:#8b5cf6,color:#4c1d95
    style Z fill:#ccfbf1,stroke:#0d9488,color:#134e4a
```

可作为工作流执行终点。

<a name="original"></a>

## 原版说明

<details>
<summary>展开查看原有文档、来源与版本说明</summary>

# scheduler-monitor-offline

Offline-ready, memory-guarded ComfyUI custom node pack (`scheduler-monitor`) prepared for air-gapped deployments and memory-bounded containers.

## Offline & Stability Hardening

- **Preflight RAM/VRAM OOM protection (`_offline_memory.py`)**: Guards large (`>= 64 MiB`) tensor allocations, concatenations, upscales, and batch repeats (`0` call sites) via ComfyUI `comfy.memory_management.check_cpu_allocation` (with cgroup v2/v1 fallback) and GPU free VRAM checks.
- **Zero startup/runtime pip installs**: Removed `install.py` / `requirements.txt` (`dependencies = []` in `pyproject.toml`) and neutralized `0` runtime pip call(s).
- **Offline-first model loading**: Enforced `local_files_only=True` on `0` HuggingFace loader/download call(s) (overridable via `COMFYUI_OFFLINE_ALLOW_DOWNLOAD=1`).
- **CPU-only & headless safety**: Guarded `1` `torch.cuda.empty_cache()` call(s) and `0` top-level `PromptServer.instance` reference(s).
- **Public sanitization**: 脱敏R2 Endpoint与S3默认域名+S3启用缺配逐项报错.
- **Built-in offline fallbacks**: none required.

## 必填配置项与缺省报错说明（Required Configuration）

本仓库公开化时已彻底清除内网地址与密钥默认值；运行时若以下必填项未配置，节点将直接抛出明确报错并指出缺失的环境变量/参数名：

| 配置项（环境变量 / 节点参数） | 说明 | 示例 / 备注 |
| --- | --- | --- |
| `SCHEDULER_MONITOR_AGENT_API` | 调度 Agent 的事件上报地址。可显式设为空以关闭 Agent 上报 | 默认 `http://localhost:8071` |
| `SCHEDULER_MONITOR_INSTANCE_API` | 上报给 Agent 的 ComfyUI 实例地址，需从 Agent 可访问 | 例如 `http://comfyui:8188` |
| `SCHEDULER_MONITOR_REDIS_URL` | Redis 广播与指标存储地址。开启 `SCHEDULER_MONITOR_ENABLE_METRICS_REDIS=true` 时需可用 | 例如 `redis://127.0.0.1:6379/0` |
| `SCHEDULER_MONITOR_S3_ENDPOINT` | 开启 `SCHEDULER_MONITOR_S3_ENABLED=true` 时必填（原默认 R2 Endpoint 已脱敏） | 如 `https://<account>.r2.cloudflarestorage.com` |
| `SCHEDULER_MONITOR_S3_ACCESS_KEY_ID` / `SCHEDULER_MONITOR_S3_SECRET_ACCESS_KEY` | 开启 S3 上传时必填凭据 | 通过 Pod Secret/环境变量注入 |
| `SCHEDULER_MONITOR_S3_PUBLIC_URL` | 关闭签名 URL（`SCHEDULER_MONITOR_S3_URL_SIGN=false`）时必填的公开访问域名 | 如 `https://<your-cdn-domain>` |


</details>
