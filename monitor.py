import asyncio
import logging
import time
from server import PromptServer
from .node import SchedulerMonitorNode
from .reporter import enqueue_event, init_reporter, should_broadcast_event, should_report_event
from .config import AGENT_API, INSTANCE_API, INSTANCE_ID, NODE_NAME, PLUGIN_NAME, INSTANCE_KEY, EVENTS_TO_LOG

# 配置日志
logger = logging.getLogger(__name__)

# 原始 send_sync 方法
_original_send_sync = None

def trigger_event_report(event, data):
    """
    在 send_sync 中调用的同步函数，将事件数据异步放入队列
    """
    if not AGENT_API:
        return
    try:
        monitor = SchedulerMonitorNode.instance
        result = monitor.handle_event(event, data)
        if not result:
            return
        event_data, metrics_data = result
        task_id = event_data.get("task_id")
        payload = {
            "machine_id": NODE_NAME,
            "instance_id": INSTANCE_ID,
            "instance_api": INSTANCE_API,
            "gpu_uuid": metrics_data.get("gpu_uuid"),
            "task_id": task_id,
            "event": event,
            "data": event_data,
            "metrics": metrics_data
        }
        # 记录日志
        logger.info("[%s][%s] 触发事件: %s, payload: %s", PLUGIN_NAME, INSTANCE_KEY, event, payload)
        # 如果不在上报范围不上报
        if not should_report_event(event, task_id):
            logger.debug("[%s][%s] 跳过上报非关键事件: %s", PLUGIN_NAME, INSTANCE_KEY, event)
            return

        submit_time = event_data.get("submit_time", time.time())
        exception_type = exception_message = None
        if "execution_error" == event:
            exception_type = data.get("exception_type")
            exception_message = data.get("exception_message")

        from .reporter import _event_loop, publish_task_event
        if _event_loop and _event_loop.is_running():
            if should_broadcast_event(event, task_id):
                asyncio.run_coroutine_threadsafe(publish_task_event(event_data.get("task_id"), event, submit_time, exception_type, exception_message), _event_loop)
            asyncio.run_coroutine_threadsafe(enqueue_event(payload), _event_loop)
        else:
            # 极端情况：无事件循环，直接运行（可能阻塞，但极少发生）
            try:
                if should_broadcast_event(event, task_id):
                    asyncio.run(publish_task_event(event_data.get("task_id"), event, submit_time, exception_type, exception_message))
                asyncio.run(enqueue_event(payload))
            except RuntimeError:
                logger.error("[%s][%s] 无法获取事件循环，丢弃事件", PLUGIN_NAME, INSTANCE_KEY)
    except Exception as e:
        logger.exception("[%s][%s] 触发事件上报时出错: %s", PLUGIN_NAME, INSTANCE_KEY, e)


def new_send_sync(event, data, sid=None):
    """
    替换后的 send_sync 方法：上报事件 + 调用原始方法
    """
    trigger_event_report(event, data)
    if EVENTS_TO_LOG:
        logger.info("[%s][%s] 事件已触发并上报 %s", PLUGIN_NAME, INSTANCE_KEY, data)
    return _original_send_sync(event, data, sid)

def setup():
    """
    初始化插件：Hook send_sync 并启动上报模块
    """
    global _original_send_sync
    server = PromptServer.instance

    if not INSTANCE_API:
        logger.error("[%s][%s] Agent 上报缺少 SCHEDULER_MONITOR_INSTANCE_API。"
                     "请填写 Agent 可访问的 ComfyUI 服务地址，例如 http://comfyui:8188。",
                     PLUGIN_NAME, INSTANCE_KEY)

    # 保存原始方法并替换
    if hasattr(server, 'send_sync') and not hasattr(server, '_scheduler_monitor_patched'):
        _original_send_sync = server.send_sync
        server.send_sync = new_send_sync
        server._scheduler_monitor_patched = True
        logger.info("[%s][%s] 已Hook server.send_sync", PLUGIN_NAME, INSTANCE_KEY)

    # 获取主事件循环并初始化上报模块
    if hasattr(server, 'loop') and server.loop:
        init_reporter(server.loop)
    else:
        logger.warning("[%s][%s] 无法获取主事件循环，上报功能可能不可用", PLUGIN_NAME, INSTANCE_KEY)
