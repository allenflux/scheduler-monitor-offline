from .node import SchedulerMonitorNode
from .monitor import setup

NODE_CLASS_MAPPINGS = {SchedulerMonitorNode.NAME: SchedulerMonitorNode}
NODE_DISPLAY_NAME_MAPPINGS = {SchedulerMonitorNode.NAME: "Scheduler Monitor (Auto)"}
__all__ = ['NODE_CLASS_MAPPINGS', 'NODE_DISPLAY_NAME_MAPPINGS']

# 初始化插件（仅在 AGENT_API 非空时启动）
from .config import AGENT_API
if AGENT_API:
    setup()
