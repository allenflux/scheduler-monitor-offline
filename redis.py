import json
import logging
import time
from typing import Optional, Dict, Any
import redis.asyncio as redis

from .config import REDIS_URL, PLUGIN_NAME, INSTANCE_KEY, ALL_METRICS_REDIS_KEY

logger = logging.getLogger(__name__)

_redis_client: Optional[redis.Redis] = None

async def get_redis_client() -> Optional[redis.Redis]:
    """获取全局 Redis 客户端，如未初始化则尝试连接"""
    global _redis_client
    if _redis_client is not None:
        return _redis_client
    if not REDIS_URL:
        return None
    try:
        _redis_client = await redis.from_url(
            REDIS_URL,
            decode_responses=True,
            socket_keepalive=True,
            socket_timeout=30,          # 读取超时 30 秒，触发后可以重新连接
            socket_connect_timeout=5,
            retry_on_timeout=True,      # 自动重试
        )
        logger.info("[%s][%s] 已创建 Redis 客户端", PLUGIN_NAME, INSTANCE_KEY)
        return _redis_client
    except Exception as e:
        logger.error("[%s][%s] Redis 客户端初始化失败（%s）。请检查 SCHEDULER_MONITOR_REDIS_URL，"
                     "例如 redis://127.0.0.1:6379/0。", PLUGIN_NAME, INSTANCE_KEY, type(e).__name__)
        return None

async def close_redis():
    global _redis_client
    if _redis_client:
        await _redis_client.close()
        _redis_client = None

async def publish_message(channel: str, message: str):
    """发布消息到指定频道"""
    client = await get_redis_client()
    if client:
        logger.info("[%s][%s] 发布消息到频道 %s: %s", PLUGIN_NAME, INSTANCE_KEY, channel, message)
        await client.publish(channel, message)

async def set_metrics(key: str, data: Dict[str, Any], ttl: int):
    """
    1. 设置实例详情 JSON，带 TTL
    2. 更新活跃实例 ZSet，score 为当前时间戳
    """
    client = await get_redis_client()
    if not client:
        return
    json_str = json.dumps(data, ensure_ascii=False)
    now = time.time()
    pipe = client.pipeline()
    pipe.set(key, json_str, ex=ttl)
    pipe.zadd(ALL_METRICS_REDIS_KEY, {INSTANCE_KEY: now})
    await pipe.execute()

async def get_json(key: str) -> Optional[dict]:
    """
    从 Redis 获取 JSON 字符串并解析为字典
    """
    client = await get_redis_client()
    if not client:
        return None
    data = await client.get(key)
    if data is None:
        return None
    try:
        return json.loads(data)
    except json.JSONDecodeError as e:
        logger.error("[%s][%s] JSON 解析失败 key=%s: %s", PLUGIN_NAME, INSTANCE_KEY, key, e)
        return None
