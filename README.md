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
