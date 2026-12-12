import os
from .gpu import GPUInfo

# ---------- 环境变量读取 ------
# 本地调试，随机生成数据
LOCAL_DEBUG = os.environ.get("SCHEDULER_MONITOR_LOCAL_DEBUG", "false").lower() == "true"
# 本地调试，GPU UUID
LOCAL_UUID = os.environ.get("SCHEDULER_MONITOR_LOCAL_UUID", "GPU-local000-1234-5678-1234-abcdefghijkl")
# 机器名称，NodeName
NODE_NAME = os.environ.get("NODE_NAME", "Local-001")
# 实例ID，唯一即可，只用于标识Headers，路由转发
INSTANCE_ID = os.environ.get("SCHEDULER_MONITOR_INSTANCE_ID", "comfy_local")
# 实例API，用于本地代理发prompt，Agent获取生成的文件
INSTANCE_API = os.environ.get("SCHEDULER_MONITOR_INSTANCE_API", "http://localhost:8000")
# GPU在容器中的位置，默认为0
GPU_DOCKER_INDEX = int(os.environ.get("SCHEDULER_MONITOR_GPU_DOCKER_INDEX", 0))
# GPU信息采集间隔，单位秒
METRICS_INTERVAL = int(os.environ.get("SCHEDULER_MONITOR_METRICS_INTERVAL", 2))
# Agent API，用于上报任务执行状态，实例性能等。若为空则不上报
AGENT_API = os.environ.get("SCHEDULER_MONITOR_AGENT_API", "http://localhost:8071")
# 上报重试配置
MAX_RETRIES = int(os.environ.get("SCHEDULER_MONITOR_MAX_RETRIES", 5))
# 重试延迟序列（秒），长度建议 >= MAX_RETRIES
RETRY_DELAYS = [1, 2, 4, 8, 16]
# 插件名称
PLUGIN_NAME = os.environ.get("SCHEDULER_MONITOR_PLUGIN_NAME", "Scheduler Monitor")

# 先获取 GPU 信息
gpu_info = GPUInfo(gpu_index=GPU_DOCKER_INDEX)
gpu_uuid = gpu_info.get_uuid()

# 实例唯一标识
INSTANCE_KEY = NODE_NAME + ':' + gpu_uuid + ':' + INSTANCE_ID

# ---------- 事件上报模式 ----------
# all: 上报所有事件；critical: 仅上报关键事件（started, success, error, interrupted, excluded）
EVENT_REPORT_MODE = os.environ.get("SCHEDULER_MONITOR_EVENT_REPORT_MODE", "critical")  # all / critical
ENABLE_METRICS_REPORT = os.environ.get("SCHEDULER_MONITOR_ENABLE_METRICS_REPORT", "true").lower() == "true"
PRELOAD_TASK_ID = os.environ.get("SCHEDULER_MONITOR_PRELOAD_TASK_ID", "preload_task")
EVENT_REPORT_PRELOAD = os.environ.get("SCHEDULER_MONITOR_EVENT_REPORT_PRELOAD", "false").lower() == "true"
EVENTS_TO_LOG = os.environ.get("SCHEDULER_MONITOR_EVENTS_TO_LOG", "false").lower() == "true"

# ---------- Redis 配置 ----------
# Redis 地址，格式 redis://[:password@]host:port/db
REDIS_URL = os.environ.get("SCHEDULER_MONITOR_REDIS_URL", "redis://localhost:6379")
# 是否启用指标写入 Redis
ENABLE_METRICS_REDIS = os.environ.get("SCHEDULER_MONITOR_ENABLE_METRICS_REDIS", "false").lower() == "true"
# 所有实例状态的有序集合 key，成员为 instanceKey（node_name:gpu_uuid:instanceID），分数为上次更新时间戳
ALL_METRICS_REDIS_KEY = os.environ.get("SCHEDULER_MONITOR_ALL_METRICS_REDIS_KEY", "instance:all_states")
# 指标在 Redis 中的 key 前缀，实际 key 为 {METRICS_REDIS_KEY_PREFIX}:{node_name}:{gpu_uuid}:{instance_id}
METRICS_REDIS_KEY = os.environ.get("SCHEDULER_MONITOR_METRICS_REDIS_KEY_PREFIX", "instance:state:") + INSTANCE_KEY
# 指标过期时间（秒）
METRICS_REDIS_TTL = int(os.environ.get("SCHEDULER_MONITOR_METRICS_REDIS_TTL", 5))
# 广播频道配置
REDIS_BROADCAST_DIRECT_CHANNEL = os.environ.get("SCHEDULER_MONITOR_REDIS_BROADCAST_DIRECT_CHANNEL_PREFIX", "comfy-ui:broadcast:direct:") + INSTANCE_KEY
REDIS_BROADCAST_GLOBAL_CHANNEL = os.environ.get("SCHEDULER_MONITOR_REDIS_BROADCAST_GLOBAL_CHANNEL", "comfy-ui:broadcast:global")
# 工作流预加载prompt缓存前缀
REDIS_WORKFLOW_PRELOAD_PREFIX = os.environ.get("SCHEDULER_MONITOR_REDIS_WORKFLOW_PRELOAD_PREFIX", "comfy-ui:workflow:preload:")
# 任务事件广播频道（开始/异常/成功）
REDIS_BROADCAST_TASK_EVENT_CHANNEL = os.environ.get("SCHEDULER_MONITOR_REDIS_BROADCAST_TASK_EVENT_CHANNEL", "")
# 指标广播
REDIS_BROADCAST_METRICS_CHANNEL = os.environ.get("SCHEDULER_MONITOR_REDIS_BROADCAST_METRICS_CHANNEL", "")

# ---------- S3文件上传配置 ----------
S3_ENABLED = os.environ.get("SCHEDULER_MONITOR_S3_ENABLED", "false").lower() == "true"
S3_ACCESS_KEY_ID = os.environ.get("SCHEDULER_MONITOR_S3_ACCESS_KEY_ID", "")
S3_SECRET_ACCESS_KEY = os.environ.get("SCHEDULER_MONITOR_S3_SECRET_ACCESS_KEY", "")
S3_REGION = os.environ.get("SCHEDULER_MONITOR_S3_REGION", "auto")
S3_BUCKET = os.environ.get("SCHEDULER_MONITOR_S3_BUCKET", "images")
S3_UPLOAD_PREFIX = os.environ.get("SCHEDULER_MONITOR_S3_UPLOAD_PREFIX", "comfyui_outputs")
S3_ENDPOINT = os.environ.get("SCHEDULER_MONITOR_S3_ENDPOINT", "")
S3_PUBLIC_URL = os.environ.get("SCHEDULER_MONITOR_S3_PUBLIC_URL", "")
S3_URL_SIGN = os.environ.get("SCHEDULER_MONITOR_S3_URL_SIGN", "false").lower() == "true"
S3_MAX_CONCURRENT = int(os.environ.get("SCHEDULER_MONITOR_S3_MAX_CONCURRENT", 5))
