import asyncio
import time
import aiohttp
import json
import logging
from .config import (
    AGENT_API, ENABLE_METRICS_REDIS, ENABLE_METRICS_REPORT, REDIS_BROADCAST_TASK_EVENT_CHANNEL,
    INSTANCE_ID, INSTANCE_KEY, LOCAL_UUID, MAX_RETRIES, METRICS_REDIS_KEY,
    METRICS_REDIS_TTL, NODE_NAME, PRELOAD_TASK_ID, REDIS_BROADCAST_METRICS_CHANNEL, REDIS_URL,
    REDIS_BROADCAST_DIRECT_CHANNEL, REDIS_BROADCAST_GLOBAL_CHANNEL, EVENT_REPORT_PRELOAD,
    RETRY_DELAYS, METRICS_INTERVAL, EVENT_REPORT_MODE, PLUGIN_NAME, S3_ENABLED
)
from .redis import set_metrics, publish_message
from .node import SchedulerMonitorNode

# 配置日志
logger = logging.getLogger(__name__)

# 事件上报队列
_event_queue = None
# 事件循环
_event_loop = None
# 复用 HTTP 会话
_http_session = None

# 定义关键事件列表（这些事件即使在 critical 模式下也上报）
CRITICAL_EVENTS = {
    "execution_start", "executed", "execution_error", "execution_interrupted", "execution_success"
}

def get_http_session():
    """返回全局 HTTP 会话（供其他模块复用）"""
    return _http_session

def should_broadcast_event(event_type: str, task_id: str = None) -> bool:
    """判断是否应该广播该事件"""
    if not EVENT_REPORT_PRELOAD and task_id == PRELOAD_TASK_ID:
        return False
    if not REDIS_BROADCAST_TASK_EVENT_CHANNEL:
        return False
    return event_type in CRITICAL_EVENTS

def should_report_event(event_type: str, task_id: str = None) -> bool:
    """判断是否应该上报该事件"""
    if not EVENT_REPORT_PRELOAD and task_id == PRELOAD_TASK_ID:
        return False
    if EVENT_REPORT_MODE == "all":
        return True
    return event_type in CRITICAL_EVENTS

async def send_report(payload, report_type, retry=0):
    """
    实际发送逻辑，返回是否成功
    """
    if not AGENT_API:
        return False

    # 使用全局会话或临时创建
    session = _http_session
    close_session = False
    if session is None:
        # 若全局会话未初始化，创建临时会话（降级）
        session = aiohttp.ClientSession()
        close_session = True

    try:
        url = f"{AGENT_API}/{report_type}"
        async with session.post(url, json=payload, timeout=5) as resp:
            if resp.status in (200, 201, 202):
                return True
            else:
                if retry > 0:
                    logger.warning("[%s][%s] 上报失败，状态码: %s (第 %d 次尝试)", PLUGIN_NAME, INSTANCE_KEY, resp.status, retry)
                else:
                    logger.error("[%s][%s] 上报失败（HTTP %s）。请检查 SCHEDULER_MONITOR_AGENT_API，"
                                 "例如 http://127.0.0.1:8071，并确认 Agent 已启动。",
                                 PLUGIN_NAME, INSTANCE_KEY, resp.status)
                    logger.debug("[%s][%s] %s payload: %s", PLUGIN_NAME, INSTANCE_KEY, report_type, json.dumps(payload, ensure_ascii=False))
                return False
    except Exception as e:
        if retry > 0:
            logger.warning("[%s][%s] 上报异常: %s (第 %d 次尝试)", PLUGIN_NAME, INSTANCE_KEY, e, retry)
        else:
            logger.error("[%s][%s] 连接 Agent 失败（%s）。请检查 SCHEDULER_MONITOR_AGENT_API，"
                         "例如 http://127.0.0.1:8071，并确认 ComfyUI 能连接该地址。",
                         PLUGIN_NAME, INSTANCE_KEY, type(e).__name__)
            logger.debug("[%s][%s] %s payload: %s", PLUGIN_NAME, INSTANCE_KEY, report_type, json.dumps(payload, ensure_ascii=False))
        return False
    finally:
        if close_session:
            await session.close()

async def enqueue_event(payload):
    """将事件放入队列，若队列未初始化则直接发送（降级）"""
    if not AGENT_API:
        return
    if _event_queue is None:
        # 降级：直接发送一次（不重试）
        await send_report(payload, 'event')
        return
    try:
        _event_queue.put_nowait((payload, 0))
    except asyncio.QueueFull:
        logger.error("[%s][%s] 事件队列已满，丢弃", PLUGIN_NAME, INSTANCE_KEY)
        logger.debug("[%s][%s] event payload: %s", PLUGIN_NAME, INSTANCE_KEY, json.dumps(payload, ensure_ascii=False))

async def event_worker():
    """后台消费者：处理事件上报，支持重试，对 executed 事件进行文件上传（幂等）"""
    from .uploader import upload_files_for_executed
    while True:
        try:
            payload, retry_count = await _event_queue.get()
            # 处理 executed 事件的文件上传（幂等）
            if (S3_ENABLED and
                payload.get("event") == "executed" and
                payload.get("data") and
                payload["data"].get("original_data")):

                original_data = payload["data"]["original_data"]
                output = original_data.get("output")
                if output and isinstance(output, dict):
                    task_id = payload["data"].get("task_id")
                    if task_id and task_id != PRELOAD_TASK_ID:
                        # 上传并更新 output（内部已做幂等检查）
                        updated_output = await upload_files_for_executed(task_id, output)
                        file_stats = updated_output.get("file_stats", {})
                        del updated_output["file_stats"]  # 移除 file_stats 字段，避免冗余
                        original_data["output"] = updated_output
                        original_data["file_stats"] = file_stats
                        payload["data"]["original_data"] = original_data
                        payload["data"]["uploaded"] = True
            success = await send_report(payload, 'event', retry_count)
            if not success and retry_count < MAX_RETRIES:
                delay = RETRY_DELAYS[retry_count] if retry_count < len(RETRY_DELAYS) else 2 ** retry_count
                logger.info("[%s][%s] 将在 %d 秒后重试事件 (尝试 %d/%d)", PLUGIN_NAME, INSTANCE_KEY, delay, retry_count + 1, MAX_RETRIES)
                await _event_queue.put((payload, retry_count + 1))
                await asyncio.sleep(delay)
            elif not success:
                logger.warning("[%s][%s] 事件达到最大重试次数，丢弃", PLUGIN_NAME, INSTANCE_KEY)
            _event_queue.task_done()
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.exception("[%s][%s] 事件消费者异常: %s", PLUGIN_NAME, INSTANCE_KEY, e)
            await asyncio.sleep(1)

async def send_metrics(payload):
    """直接发送指标，失败只记录日志"""
    await send_report(payload, 'metrics')

async def async_report_gpu():
    """获取当前GPU指标并上报"""
    monitor = SchedulerMonitorNode.instance
    payload = monitor.getMetrics()
    logger.debug("[%s][%s] 获取GPU指标: %s", PLUGIN_NAME, INSTANCE_KEY, payload)
    if ENABLE_METRICS_REDIS:
        await set_metrics(METRICS_REDIS_KEY, payload, METRICS_REDIS_TTL)
    if REDIS_BROADCAST_METRICS_CHANNEL:
        await publish_message(REDIS_BROADCAST_METRICS_CHANNEL, json.dumps({
            "instance_key": INSTANCE_KEY,
            "metrics": payload,
            "timestamp": time.time()
        }))
    if ENABLE_METRICS_REPORT:
        await send_metrics(payload)

async def gpu_report_loop():
    """定时上报GPU指标"""
    while True:
        await async_report_gpu()
        await asyncio.sleep(METRICS_INTERVAL)

# 发布任务事件广播
async def publish_task_event(task_id: str, event: str, submit_time: float = None, exception_type: str = None, exception_message: str = None):
    """发布任务开始或成功事件到 Redis 广播"""
    if not should_broadcast_event(event, task_id):
        return
    message = json.dumps({
        "task_id": task_id,
        "event": event,
        "machine_id": NODE_NAME,
        "instance_id": INSTANCE_ID,
        "gpu_uuid": LOCAL_UUID,
        "exception_type": exception_type, # torch.OutOfMemoryError
        "exception_message": exception_message,
        "submit_time": submit_time or time.time()
    })
    logger.debug("[%s][%s] 准备发布任务事件广播: task_id=%s, event=%s, message=%s", PLUGIN_NAME, INSTANCE_KEY, task_id, event, message)
    await publish_message(REDIS_BROADCAST_TASK_EVENT_CHANNEL, message)

async def redis_subscriber():
    """订阅广播频道，处理 unload/preload 命令"""
    if not REDIS_URL:
        return
    from .redis import get_redis_client
    while True:
        client = await get_redis_client()
        if not client:
            await asyncio.sleep(5)
            continue
        pubsub = client.pubsub()
        await pubsub.subscribe(REDIS_BROADCAST_DIRECT_CHANNEL)
        logger.info("[%s][%s] 已订阅 Redis 广播频道: %s", PLUGIN_NAME, INSTANCE_KEY, REDIS_BROADCAST_DIRECT_CHANNEL)
        await pubsub.subscribe(REDIS_BROADCAST_GLOBAL_CHANNEL)
        logger.info("[%s][%s] 已订阅 Redis 广播频道: %s", PLUGIN_NAME, INSTANCE_KEY, REDIS_BROADCAST_GLOBAL_CHANNEL)
        try:
            async for message in pubsub.listen():
                logger.debug("[%s][%s] 收到 Redis 广播消息: %s", PLUGIN_NAME, INSTANCE_KEY, message)
                if message['type'] != 'message':
                    continue
                # channel = message['channel']
                data = message['data']
                try:
                    cmd = json.loads(data)
                except:
                    cmd = {"action": data, "target": ""}
                action = cmd.get("action")
                target = cmd.get("target", "")
                # 检查是否发给本实例，若 target 不为空且不匹配实例ID则忽略
                if target and target != INSTANCE_KEY:
                    continue
                monitor = SchedulerMonitorNode.instance
                # 处理 workflow 更新广播：清除内存缓存
                if action == "workflow":
                    workflow = cmd.get("name")
                    if workflow:
                        monitor.clear_workflow_cache(workflow)
                        logger.info("[%s][%s] 收到 workflow_update 广播，已清除缓存: %s", PLUGIN_NAME, INSTANCE_KEY, workflow)
                    continue
                # 处理任务中断
                if action == "interrupt":
                    task_id = cmd.get("task_id")
                    monitor.interrupt_task(task_id)
                    logger.info("[%s][%s] 收到 interrupt 广播，已中断任务: %s", PLUGIN_NAME, INSTANCE_KEY, task_id)
                    continue
                # 检查是否有任务运行
                running_tasks, _ = monitor.get_task_ids()
                if running_tasks and len(running_tasks) > 0:
                    logger.info("[%s][%s] 收到 %s 广播，但当前有任务运行，忽略", PLUGIN_NAME, INSTANCE_KEY, action)
                    continue
                if action == "unload":
                    logger.info("[%s][%s] 收到 unload 广播，卸载所有模型", PLUGIN_NAME, INSTANCE_KEY)
                    monitor.unload_all_models()
                    continue
                if action == "preload":
                    workflow = cmd.get("name")
                    if workflow:
                        logger.info("[%s][%s] 收到 preload 广播，开始预加载工作流 %s", PLUGIN_NAME, INSTANCE_KEY, workflow)
                        await monitor.preload_workflow_by_name(workflow)
                    else:
                        logger.warning("[%s][%s] preload 广播缺少 workflow 字段", PLUGIN_NAME, INSTANCE_KEY)
                    continue
        except (ConnectionError, TimeoutError) as e:
            logger.warning("[%s][%s] Redis 连接异常（%s）。请检查 SCHEDULER_MONITOR_REDIS_URL，"
                           "例如 redis://127.0.0.1:6379/0。5 秒后重连。",
                           PLUGIN_NAME, INSTANCE_KEY, type(e).__name__)
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.warning("[%s][%s] Redis 订阅异常（%s）。请检查 SCHEDULER_MONITOR_REDIS_URL "
                           "及 Redis 服务配置，5 秒后重连。", PLUGIN_NAME, INSTANCE_KEY, type(e).__name__)
            await asyncio.sleep(5)

def init_reporter(loop):
    """
    初始化上报模块，需在事件循环启动后调用
    """
    global _event_queue, _event_loop, _http_session
    if ENABLE_METRICS_REDIS and not REDIS_URL:
        logger.error("[%s][%s] SCHEDULER_MONITOR_ENABLE_METRICS_REDIS 已开启，缺少 SCHEDULER_MONITOR_REDIS_URL。"
                     "请填写 Redis 地址，例如 redis://127.0.0.1:6379/0。", PLUGIN_NAME, INSTANCE_KEY)
    _event_loop = loop
    _event_queue = asyncio.Queue(maxsize=1000)
    # 创建全局 HTTP 会话，复用连接
    _http_session = aiohttp.ClientSession()
    loop.create_task(event_worker())
    if AGENT_API:
        loop.create_task(gpu_report_loop())
     # 启动 Redis 订阅任务
    if REDIS_URL:
        loop.create_task(redis_subscriber())
    logger.info("[%s][%s] 上报队列已启动，容量1000，HTTP会话已复用", PLUGIN_NAME, INSTANCE_KEY)
