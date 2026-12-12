import asyncio
import os
import logging
import time
from typing import Dict, Any
from folder_paths import get_output_directory
from .config import S3_ENABLED, S3_UPLOAD_PREFIX, NODE_NAME, PLUGIN_NAME
from .s3 import upload_file_async

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def upload_files_for_executed(task_id: str, output_dict: Dict[str, Any]) -> Dict[str, Any]:
    """
    异步上传 executed 事件中的所有输出文件（幂等：已上传的文件跳过）
    返回更新后的 output_dict，并在顶层添加 file_stats 统计信息。
    统计信息包含所有 type=='output' 的文件（无论是否已经上传过）。
    """
    if not S3_ENABLED:
        return output_dict

    # 记录处理开始时间（秒级时间戳）
    process_start_time = time.time()

    output_dir = get_output_directory()

    # 收集所有 type == "output" 的文件（用于统计）
    all_output_files = []  # 每个元素为 (node_key, idx, file_map, local_path, filesize)
    for node_key, file_list in output_dict.items():
        if not isinstance(file_list, list):
            continue
        for idx, file_map in enumerate(file_list):
            if not isinstance(file_map, dict):
                continue
            if file_map.get("type") != "output":
                continue

            filename = file_map.get("filename")
            subfolder = file_map.get("subfolder", "")
            if not filename:
                continue

            # 构建本地路径
            if subfolder:
                local_path = os.path.join(output_dir, subfolder, filename)
            else:
                local_path = os.path.join(output_dir, filename)

            # 获取文件大小（本地存在则取实际大小，否则为0，与Go中下载失败大小=0对齐）
            filesize = 0
            if os.path.isfile(local_path):
                filesize = os.path.getsize(local_path)

            all_output_files.append((node_key, idx, file_map, local_path, filesize))

    # 统计信息：文件数量 + 总大小
    process_files = len(all_output_files)
    process_file_size = sum(filesize for (_, _, _, _, filesize) in all_output_files)

    # 筛选需要上传的文件（未上传过且本地存在）
    tasks = []
    updates = []  # (node_key, idx, file_map, local_path, s3_key)
    for node_key, idx, file_map, local_path, filesize in all_output_files:
        # 幂等性检查：如果已有 s3_url 或 uploaded 为 True，跳过上传
        if file_map.get("uploaded") or file_map.get("s3_url"):
            continue

        if not os.path.isfile(local_path):
            logger.warning("[%s][%s][%s] 文件不存在，跳过上传: %s", PLUGIN_NAME, NODE_NAME, task_id, local_path)
            file_map["uploaded"] = False
            file_map["s3_error"] = "File not found"
            output_dict[node_key][idx] = file_map
            continue

        # 生成 S3 key（包含时间戳和文件大小，避免冲突）
        upload_start = time.monotonic()
        file_ext = os.path.splitext(file_map["filename"])[1]
        new_filename = f"{upload_start}.{filesize}{file_ext.lower()}"
        subfolder = file_map.get("subfolder", "")
        if subfolder:
            s3_key = f"{S3_UPLOAD_PREFIX}/{task_id}/{subfolder}/{new_filename}"
        else:
            s3_key = f"{S3_UPLOAD_PREFIX}/{task_id}/{new_filename}"
        s3_key = s3_key.replace("\\", "/")

        # 记录文件大小到 file_map（供后续使用）
        file_map["file_size"] = filesize

        tasks.append(upload_file_async(local_path, s3_key))
        updates.append((node_key, idx, file_map, local_path, s3_key))

    # 并发上传需要上传的文件
    if tasks:
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for (node_key, idx, file_map, local_path, s3_key), result in zip(updates, results):
            if isinstance(result, Exception):
                logger.error("[%s][%s][%s] 上传失败 %s: %s", PLUGIN_NAME, NODE_NAME, task_id, file_map.get('filename'), result)
                file_map["uploaded"] = False
                file_map["s3_error"] = str(result)
            else:
                object_url, signed_url = result
                file_map["uploaded"] = True
                file_map["s3_object_url"] = object_url
                file_map["s3_url"] = signed_url
            output_dict[node_key][idx] = file_map

    # 记录处理结束时间并计算耗时
    process_end_time = time.time()
    process_time = process_end_time - process_start_time

    # 第五步：添加统计信息到 output_dict
    file_stats = {
        "process_start_time": process_start_time,
        "process_end_time": process_end_time,
        "process_time": process_time,
        "process_files": process_files,
        "process_file_size": process_file_size,
    }
    output_dict["file_stats"] = file_stats

    return output_dict
