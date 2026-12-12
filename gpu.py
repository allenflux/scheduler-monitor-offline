import torch
import logging

logger = logging.getLogger(__name__)

class GPUInfo:
    def __init__(self, gpu_index):
        self.gpu_index = gpu_index
        self.gpu_available = torch.cuda.is_available()
        self.pynvml = None
        self.pynvml_loaded = False
        self.load_pynvml()

    def load_pynvml(self):
        if not self.gpu_available:
            logger.warning("GPU不可用，无法加载pynvml")
            return
        try:
            import pynvml
            self.pynvml = pynvml
            self.pynvml.nvmlInit()
            self.pynvml_loaded = True
            logger.info("pynvml (NVIDIA) initialized.")
        except ImportError as e:
            logger.error('pynvml is not installed. ' + str(e))
        except Exception as e:
            logger.error('Could not init pynvml (NVIDIA). ' + str(e))

    def get_uuid(self):
        if self.pynvml_loaded:
            try:
                handle = self.pynvml.nvmlDeviceGetHandleByIndex(self.gpu_index)
                uuid = self.pynvml.nvmlDeviceGetUUID(handle)
                return uuid
            except Exception as e:
                logger.error("Could not get GPU UUID. %s", e)
                return "unknown-uuid"
        else:
            from .config import LOCAL_UUID
            return LOCAL_UUID

    def get_gpu_info(self):
        if self.pynvml_loaded:
            try:
                handle = self.pynvml.nvmlDeviceGetHandleByIndex(self.gpu_index)
                uuid = self.pynvml.nvmlDeviceGetUUID(handle)
                gpu_info = self.pynvml.nvmlDeviceGetMemoryInfo(handle)
                utilization = self.pynvml.nvmlDeviceGetUtilizationRates(handle)
                temperature = self.pynvml.nvmlDeviceGetTemperature(handle, self.pynvml.NVML_TEMPERATURE_GPU)
                data = {
                    'gpu_uuid': uuid,
                    'vram_used': gpu_info.used / (1024 ** 2),
                    'vram_free': gpu_info.free / (1024 ** 2),
                    'vram_total': gpu_info.total / (1024 ** 2),
                    'temperature': temperature,
                    'gpu_util': utilization.gpu,
                    'mem_util': utilization.memory
                }
            except Exception as e:
                logger.error("Could not get GPU info. %s", e)
        else:
            data = self.generate_gpu_metrics()
        return data

    def generate_gpu_metrics(self):
        """
        随机生成 GPU 状态数据，满足以下条件：
        - 总显存 (vram_total) >= 60 GB
        - 空闲显存 (vram_free) >= 40 GB
        - 已用显存 (vram_used) = vram_total - vram_free
        - 温度 (temperature) 在 30 ~ 70 之间
        - GPU 使用率 (gpu_util) 和 显存使用率 (mem_util) 均 < 80
        单位：显存相关字段为 MiB（1 GB = 1024 MiB）
        """
        import random
        from .config import LOCAL_DEBUG, LOCAL_UUID

        if not LOCAL_DEBUG:
            return {
                'gpu_uuid': LOCAL_UUID,
                'vram_used': -1,
                'vram_free': -1,
                'vram_total': -1,
                'temperature': -1,
                'gpu_util': -1,
                'mem_util': -1
            }
        # 显存单位：MiB
        MIN_TOTAL = 60 * 1024   # 60 GB
        MIN_FREE = 40 * 1024    # 40 GB
        MAX_TOTAL = 128 * 1024  # 128 GB，可自行调整上限
        # 生成总显存（至少 60 GB）
        vram_total = random.randint(MIN_TOTAL, MAX_TOTAL)
        # 生成空闲显存（至少 40 GB，且不超过总显存）
        vram_free = random.randint(MIN_FREE, vram_total)
        # 计算已用显存
        vram_used = vram_total - vram_free
        # 温度（整数，30~70）
        temperature = random.randint(30, 70)
        # GPU 使用率（整数，10~79）
        gpu_util = random.randint(10, 79)
        # 显存使用率（整数，10~79）
        mem_util = random.randint(10, 79)

        return {
            'gpu_uuid': LOCAL_UUID,
            'vram_used': vram_used,
            'vram_free': vram_free,
            'vram_total': vram_total,
            'temperature': temperature,
            'gpu_util': gpu_util,
            'mem_util': mem_util
        }
