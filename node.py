
# [comfyui-offline] 运行前内存预检与离线安全辅助加载
def _load_offline_mem_helper():
    import importlib.util as _iu, os as _os, sys as _sys
    _k = '_comfy_offline_mem_374b20e8b4'
    _m = _sys.modules.get(_k)
    if _m is None:
        _p = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '.', '_offline_memory.py'))
        _sp = _iu.spec_from_file_location(_k, _p)
        _m = _iu.module_from_spec(_sp)
        _sys.modules[_k] = _m
        _sp.loader.exec_module(_m)
    return _m
_om = _load_offline_mem_helper()
import time
import logging
import aiohttp
import comfy.model_management as model_mgmt
from server import PromptServer
from .gpu import GPUInfo
from .config import GPU_DOCKER_INDEX, INSTANCE_ID, INSTANCE_API, NODE_NAME, PLUGIN_NAME, INSTANCE_KEY, PRELOAD_TASK_ID

NODE_STATUS_RUNNING = "running"
NODE_STATUS_FINISHED = "finished"

# 配置日志
logger = logging.getLogger(__name__)

class SchedulerMonitorNode:
    NAME = "SchedulerMonitorNode"

    def __init__(self):
        # GPU信息，传递Docker Index，一般永远都是0
        self.gpu_info = GPUInfo(gpu_index=GPU_DOCKER_INDEX)
        # 工作流状态
        self.current_task_id = None
        self.start_perf = None              # 工作流开始时间，毫秒级
        self.start_time = None              # 工作流开始时间，时间戳
        self.current_node_id = None
        self.current_node_start_perf = None # 当前节点开始时间，毫秒级
        self.current_node_start_time = None # 当前节点开始时间，时间戳
        self.current_node_step_id = None
        self.current_node_step_start_perf = None # 当前节点小步开始时间，毫秒级
        self.current_node_step_start_time = None # 当前节点小步开始时间，时间戳
        self.last_executed_node_id = None
        # 节点信息
        self.executed_nodes = []        # 已执行节点记录
        self.node_stat = {} # 节点执行信息
        # 事件处理函数映射
        # https://docs.comfy.org/zh-CN/development/comfyui-server/comms_messages
        self.event_handlers = {
            "execution_start": self.on_execution_start, # 工作流开始
            "executing": self.on_executing, # 工作流节点 Node 执行中
            "execution_cached": self.on_execution_cached, # 缓存的工作流节点 Node
            "executed": self.on_executed, # 输出节点 Node 执行结束
            "execution_error": self.on_execution_error, # 工作流执行出错
            "execution_interrupted": self.on_execution_interrupted, # 工作流执行中断
            "execution_success": self.on_execution_success, # 工作流成功
            "progress_state": self.on_progress_state, # 工作流节点 Node 进度状态，有running和finished
            "progress": self.on_progress, # 工作流节点 Node 中的第几小步结束
            "status": self.on_status # 状态切换，在工作流执行成功发触发
        }
        self.workflow_cache = {}  # {workflow_name: workflow_data_dict}
        self.http_session = aiohttp.ClientSession()

    def getMetrics(self):
        """
        收集指标（GPU、队列、模型等）
        """
        gpu_metrics = self.gpu_info.get_gpu_info()
        # 获取当前正在运行和待处理的任务ID
        running_task_ids, pending_task_ids = self.get_task_ids()

        return {
            'machine_id': NODE_NAME,
            'instance_id': INSTANCE_ID,
            'instance_api': INSTANCE_API,
            'submit_time': time.time(),
            'running_tasks': len(running_task_ids),
            'pending_tasks': len(pending_task_ids),
            'running_task_ids': ','.join(running_task_ids),
            'pending_task_ids': ','.join(pending_task_ids),
            'task_id': self.current_task_id,
            'node_id': self.current_node_id,
            'node_step_id': self.current_node_step_id,
            **gpu_metrics,
        }
    
    def interrupt_task(self, task_id=None):
        """中断工作流"""
        if not self.current_node_id:
            logger.warning("[%s][%s] 没有正在运行的工作流可供中断", PLUGIN_NAME, INSTANCE_KEY)
            return False
        if task_id and self.current_task_id != task_id:
            logger.warning("[%s][%s] 请求中断的工作流ID与当前运行的工作流ID不匹配: %s != %s", PLUGIN_NAME, INSTANCE_KEY, task_id, self.current_task_id)
            return False
        import nodes
        nodes.interrupt_processing()
        logger.info("[%s][%s] 已请求中断工作流: %s", PLUGIN_NAME, INSTANCE_KEY, self.current_task_id)
        return True

    def unload_all_models(self):
        """卸载所有模型，释放显存"""
        try:
            # 清除模型缓存
            if hasattr(model_mgmt, 'unload_all_models'):
                model_mgmt.unload_all_models()
            # 清理 CUDA 缓存
            import torch
            _om.guarded_cuda_empty_cache()
            logger.info("[%s][%s] 已卸载所有模型并清理显存", PLUGIN_NAME, INSTANCE_KEY)
            return True
        except Exception as e:
            logger.error("[%s][%s] 卸载模型失败: %s", PLUGIN_NAME, INSTANCE_KEY, e)
            return False

    async def get_workflow_data(self, workflow_name: str):
        """
        异步获取 workflow 数据（内存缓存 + Redis）
        返回 dict 或 None
        """
        # 内存缓存
        if workflow_name in self.workflow_cache:
            return self.workflow_cache[workflow_name]
        
        # 从 Redis 读取
        from .redis import get_json
        from .config import REDIS_WORKFLOW_PRELOAD_PREFIX
        
        data = await get_json(REDIS_WORKFLOW_PRELOAD_PREFIX + workflow_name)
        if data:
            self.workflow_cache[workflow_name] = data
        return data

    def clear_workflow_cache(self, workflow_name: str):
        """同步清除内存缓存"""
        if workflow_name in self.workflow_cache:
            del self.workflow_cache[workflow_name]
            logger.info("[%s][%s] 已清除 workflow 缓存: %s", PLUGIN_NAME, INSTANCE_KEY, workflow_name)

    async def preload_workflow_by_name(self, workflow_name: str):
        """根据 workflow 名称预加载工作流"""
        workflow_data = await self.get_workflow_data(workflow_name)
        if not workflow_data:
            logger.warning("[%s][%s] 未找到 workflow 数据: %s", PLUGIN_NAME, INSTANCE_KEY, workflow_name)
            return False
        return await self.preload_workflow(workflow_data)

    async def preload_workflow(self, prompt: dict):
        """
        预加载工作流：提交一个 prompt 到本地 ComfyUI 进行预热。
        注意：这会实际执行工作流，请确保工作流是轻量的或仅为加载模型而设计。
        只加载模型，后期改动
        """
        server = PromptServer.instance
        running_tasks, _ = server.prompt_queue.get_current_queue()
        if running_tasks:
            logger.warning("[%s][%s] 当前有任务运行中，跳过预加载", PLUGIN_NAME, INSTANCE_KEY)
            return False

        # 使用全局会话或临时创建
        session = self.http_session
        close_session = False
        if session is None:
            # 若全局会话未初始化，创建临时会话（降级）
            session = aiohttp.ClientSession()
            close_session = True
        try:
            url = f"http://127.0.0.1:{server.port}/prompt"
            payload = {
                "prompt_id": PRELOAD_TASK_ID,
                "client_id": INSTANCE_KEY,
                "prompt": prompt
            }
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=60)) as resp:
                if resp.status == 200:
                    logger.info("[%s][%s] 预加载工作流已提交", PLUGIN_NAME, INSTANCE_KEY)
                    return True
                else:
                    response_text = await resp.text()
                    logger.error("[%s][%s] 预加载失败，状态码: %s，响应: %s", PLUGIN_NAME, INSTANCE_KEY, resp.status, response_text)
                    return False
        except Exception as e:
            logger.exception("[%s][%s] 预加载工作流异常: %s", PLUGIN_NAME, INSTANCE_KEY, e)
            return False
        finally:
            if close_session:
                await session.close()

    def reset_workflow(self):
        """重置工作流状态，但不清除 start_time（start_time 在真正开始时设置）"""
        self.current_task_id = None
        self.current_node_id = None
        self.current_node_start_perf = None
        self.current_node_start_time = None
        self.current_node_step_id = None
        self.current_node_step_start_perf = None
        self.current_node_step_start_time = None
        self.last_executed_node_id = None
        self.executed_nodes = []
        self.node_stat = {}

    def get_task_ids(self):
        """获取所有待处理任务的ID"""
        server = PromptServer.instance
        running_tasks, pending_tasks = server.prompt_queue.get_current_queue()
        running_task_ids = [task[1] for task in running_tasks]
        pending_task_ids = [task[1] for task in pending_tasks]
        return (running_task_ids, pending_task_ids)

    def start_workflow(self, prompt_id):
        """开始新工作流时初始化"""
        if self.current_task_id != prompt_id:
            self.reset_workflow()
            self.current_task_id = prompt_id
            # 记录真正开始时间
            self.start_perf = time.perf_counter()
            # 记录开始时间戳
            self.start_time = time.time()

    def prepare_execution_data(self, status, data):
        """准备上报数据"""
        event_data = {
            "task_id": self.current_task_id, # 使用task_id上报，与调度器统一
            "status": status,
            "executed_nodes": self.executed_nodes,
            "total_executed_nodes": len(self.executed_nodes),
            "node_stat": self.node_stat,
            "original_data": data,
            "uploaded": False,
            "start_time": self.start_time,
            "submit_time": time.time(),
            "total_execution_time": round(time.perf_counter() - self.start_perf, 4) if self.start_perf else None
        }
        # 每次上报事件信息时，都附带上报一次实例指标信息
        # 避免实际指标上报间隔期间，如果好几个节点完成了，会遗漏完成的节点相应的指标信息
        metrics_data = self.getMetrics()
        return (event_data, metrics_data)

    def add_executed_node(self, node_id, execution_time=-1):
        """记录一个已执行节点"""
        node_id = str(node_id)
        # 节点从缓存获取时开始时间等于结束时间
        end_time = time.time()

        if execution_time < 0:
            execution_time = round(time.perf_counter() - self.current_node_start_perf, 4) if self.current_node_start_perf else 0
        start_time = self.current_node_start_time if self.current_node_start_time and execution_time > 0 else end_time

        self.executed_nodes.append({
            "node_id": node_id,
            "start_time": start_time,
            "end_time": end_time,
            "execution_time": execution_time
        })

    def update_node_stat(self, node_id, status = NODE_STATUS_RUNNING, execution_time=-1):
        """更新已执行节点的状态"""
        if node_id is None:
            return
        node_id = str(node_id)
        # 判断 node_id 是否存在字典 node_stat中
        if node_id not in self.node_stat:
            start_time = self.current_node_start_time if self.current_node_start_time else time.time()
            start_perf = self.current_node_start_perf if self.current_node_start_perf else time.perf_counter()
            self.node_stat[node_id] = {
                "node_id": node_id,
                "start_time": start_time,
                "start_perf": start_perf,
                "end_time": None,
                "execution_time": 0,
                "status": None,
                "steps": {}
            }
        # 更新状态
        self.node_stat[node_id]["status"] = status
        # 更新完成时间和执行时间
        if NODE_STATUS_FINISHED == status:
            if execution_time < 0:
                # 先从节点对象开始时间，再从当前节点开始时间，最后从 perf_counter 获取
                start_perf = self.node_stat[node_id]["start_perf"] if self.node_stat[node_id]["start_perf"] else self.current_node_start_perf if self.current_node_start_perf else time.perf_counter()
                execution_time = round(time.perf_counter() - start_perf, 4)
            self.node_stat[node_id]["end_time"] = time.time()
            self.node_stat[node_id]["execution_time"] = execution_time

    def update_node_step_stat(self, node_id, step_id, steps, status = NODE_STATUS_RUNNING):
        # 更新节点小步状态
        node_id = str(node_id)
        step_id = str(step_id)
        if node_id not in self.node_stat:
            return
        if step_id not in self.node_stat[node_id]["steps"]:
            start_time = self.current_node_step_start_time if self.current_node_step_start_time else time.time()
            start_perf = self.current_node_step_start_perf if self.current_node_step_start_perf else time.perf_counter()
            self.node_stat[node_id]["steps"][step_id] = {
                "step": int(step_id),
                "steps": int(steps),
                "start_time": start_time,
                "start_perf": start_perf,
                "end_time": None,
                "execution_time": 0,
                "status": None
            }
        self.node_stat[node_id]["steps"][step_id]["status"] = status
        if NODE_STATUS_FINISHED == status:
            start_perf = self.node_stat[node_id]["steps"][step_id]["start_perf"] if self.node_stat[node_id]["steps"][step_id]["start_perf"] else self.current_node_step_start_perf if self.current_node_step_start_perf else time.perf_counter()
            self.node_stat[node_id]["steps"][step_id]["end_time"] = time.time()
            self.node_stat[node_id]["steps"][step_id]["execution_time"] = round(time.perf_counter() - start_perf, 4)

    def start_node(self, node_id, data):
        """开始执行新节点"""
        self.current_node_id = node_id
        self.current_node_start_perf = time.perf_counter()
        self.current_node_start_time = time.time()
        # 记录信息
        self.update_node_stat(node_id, status=NODE_STATUS_RUNNING)
        # 准备返回数据
        return self.prepare_execution_data("node_running", data)

    def start_node_step(self, node_id, step_id, steps, data):
        """开始执行新节点的小步"""
        self.current_node_step_id = str(step_id)
        self.current_node_step_start_perf = time.perf_counter()
        self.current_node_step_start_time = time.time()
        # 记录信息
        self.update_node_step_stat(node_id, step_id, steps, status=NODE_STATUS_RUNNING)
        # 准备返回数据
        return self.prepare_execution_data("node_step_running", data)

    def end_node_step(self, steps, data):
        """结束当前节点的小步并记录"""
        if not self.current_node_id or not self.current_node_step_id:
            return
        self.update_node_step_stat(self.current_node_id, self.current_node_step_id, steps, status=NODE_STATUS_FINISHED)
        output = self.prepare_execution_data("node_step_finished", data)
        # 完成后重置，避免Metrics上报带上
        self.reset_node_step()
        # 返回信息
        return output

    def reset_node_step(self):
        self.current_node_step_id = None
        self.current_node_step_start_perf = None
        self.current_node_step_start_time = None

    def end_node(self, node_id, data):
        """结束当前节点并记录"""
        self.update_node_stat(node_id, status=NODE_STATUS_FINISHED)
        self.add_executed_node(node_id)
        output = self.prepare_execution_data("node_finished", data)
        # 完成后重置，避免Metrics上报带上
        self.reset_node()
        return output

    def reset_node(self):
        self.current_node_id = None
        self.current_node_start_perf = None
        self.current_node_start_time = None

    def finish_current_workflow(self):
        """结束当前工作流并记录"""
        self.reset_workflow()

    # ---------- 事件处理 ----------
    def on_execution_start(self, data):
        prompt_id = data.get("prompt_id")
        if not prompt_id:
            return None
        self.start_workflow(prompt_id)
        return self.prepare_execution_data("started", data)

    def on_executing(self, data):
        node_id = data.get("node")
        prompt_id = data.get("prompt_id")
        if prompt_id != self.current_task_id:
            return None

        # 节点结束由 on_progress_state 处理
        if node_id is not None and self.current_node_id != node_id:
            # 开始新节点
            return self.start_node(node_id, data)
        return None

    def on_progress_state(self, data):
        prompt_id = data.get("prompt_id")
        if prompt_id != self.current_task_id:
            return
        # 节点开始由 on_executing 处理
        if not self.current_node_id:
            return
        # nodes 包含了所有已完成节点和新节点信息
        nodes = data.get("nodes", {})
        if self.current_node_id not in nodes:
            return
        node = nodes[self.current_node_id]
        state = node.get("state")
        # 当前步骤和总步骤数
        step_id = node.get("value", 0)
        steps = node.get("max", 1)
        # 节点完成
        if NODE_STATUS_FINISHED == state:
            # 完成最后一小步骤
            if step_id > 0 and step_id == steps:
                self.end_node_step(steps, data)
            return self.end_node(self.current_node_id, data)
        # 节点运行中
        if NODE_STATUS_RUNNING == state:
            if step_id > 1:
                # 结束上一步，下一步开始在progress处理
                return self.end_node_step(steps, data)
        return

    def on_progress(self, data):
        prompt_id = data.get("prompt_id")
        if prompt_id != self.current_task_id:
            return
        node_id = data.get("node")
        if node_id != self.current_node_id:
            return
        step_id = data.get("value")
        if step_id < 1:
            return
        steps = data.get("max", 1)
        # 开始步骤
        return self.start_node_step(node_id, step_id, steps, data)

    def on_status(self, data):
        # 先不做任何处理
        return

    def on_execution_cached(self, data):
        """
        Data结构 {'nodes': ['4', '5', '6', '7'], 'prompt_id': 'f1ac8ac8-0081-413d-ad17-a209987a38f2', 'timestamp': 1774877127701}
        """
        prompt_id = data.get("prompt_id")
        cached_nodes = data.get("nodes", [])
        if prompt_id != self.current_task_id:
            return
        if len(cached_nodes) == 0:
            return
        self.current_node_start_perf = time.perf_counter()
        self.current_node_start_time = time.time()
        for node_id in cached_nodes:
            # 记录缓存节点
            self.current_node_id = node_id
            self.update_node_stat(node_id, status=NODE_STATUS_FINISHED, execution_time=0)
            self.add_executed_node(node_id, execution_time=0)
        self.current_node_start_perf = None
        self.current_node_start_time = None
        self.current_node_id = None
        return self.prepare_execution_data("cached", data)

    def on_executed(self, data):
        return self.prepare_execution_data("executed", data)

    def on_execution_success(self, data):
        result = self.prepare_execution_data("success", data)
        self.finish_current_workflow()
        return result

    def on_execution_error(self, data):
        result = self.prepare_execution_data("error", data)
        self.finish_current_workflow()
        return result

    def on_execution_interrupted(self, data):
        result = self.prepare_execution_data("interrupted", data)
        self.finish_current_workflow()
        return result

    def handle_event(self, event_type, data):
        handler = self.event_handlers.get(event_type)
        if handler:
            try:
                return handler(data)
            except Exception as e:
                logger.error("[%s][%s] Error handling %s %s: %s", PLUGIN_NAME, INSTANCE_KEY, event_type, data, e)
        return

    @classmethod
    def INPUT_TYPES(s):
        return {"required": {}}

    RETURN_TYPES = ()
    FUNCTION = "do_nothing"
    OUTPUT_NODE = True
    CATEGORY = "utils"

    def do_nothing(self):
        return ()

# 全局单例实例
SchedulerMonitorNode.instance = SchedulerMonitorNode()
