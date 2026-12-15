# Scheduler Monitor

简体中文 · [English](README.en.md)

## 简介

在 ComfyUI 运行工作流时采集耗时和显存数据，帮助定位瓶颈。当前默认镜像暂不包含此扩展。

**主要功能**

- 记录工作流执行事件和各阶段耗时
- 采集 GPU 运行指标
- 异步排队上报，失败时可重试

<a name="catalog"></a>

[查看参数与接线图](#ports)

## 示例

<details>
<summary>对照耗时和显存定位瓶颈</summary>

相关节点　[Scheduler Monitor (Auto)](#node-1)

![对照耗时和显存定位瓶颈](docs-cn/art/workflow.svg)

![Scheduler Monitor (Auto) 接线图](docs-cn/art/node-001.svg)

</details>

## 使用方法

配置上报服务后，选一份常用工作流连续运行两次。对照每个节点的时间戳和显存曲线，区分首次加载耗时和重复推理耗时。

<a name="install"></a>

## 安装

此扩展暂不加入默认镜像，以下命令仅供单独安装。

先安装 [ComfyUI](https://github.com/Comfy-Org/ComfyUI) 和 `comfy-cli`，将 CLI 指向提供此版本的 Registry。

```bash
comfy node install scheduler-monitor-offline@1.0.6 --mode local --no-deps --exit-on-fail
```

`--no-deps` 会跳过依赖安装，运行时使用镜像和包中已有的依赖。重启 ComfyUI 后加载扩展。

参考环境为 Linux x86_64、Python 3.12 和 ComfyUI 0.48.1。

<a name="ports"></a>

## 参数与接线图

<a name="node-1"></a>

<details>
<summary>Scheduler Monitor (Auto)</summary>

工作流标识 `SchedulerMonitorNode`　·　菜单 `utils`

![Scheduler Monitor (Auto) · 接线图](docs-cn/art/node-001.svg)

可作为工作流执行终点。

</details>

---

[打包说明](PACKAGING.md)

<a name="original"></a>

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
