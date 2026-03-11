import requests
import base64
import time
import sys
import os
import io
from PIL import Image  # 需要安装: pip install Pillow

# ================= 配置 =================
API_URL = "http://47.112.108.141:9000"
IMAGE_PATH = "C:/Users/chenchen/Downloads/OIP-C (1).jpg"
PROMPT = "把猫换成狗"

# 定义允许的固定尺寸 (宽, 高)
# 这些尺寸通常是 64 的倍数，且配合模型训练时的常用分辨率
ALLOWED_SIZES = [
    (1024, 1024),  # 1:1 方图 (最常用)
    (1152, 768),   # 3:2 横图
    (768, 1152),   # 2:3 竖图
    (1280, 720),   # 16:9 宽屏
    (720, 1280)    # 9:16 手机屏
]
# =======================================

def get_closest_size(width, height):
    """
    计算原图长宽比，从 ALLOWED_SIZES 中找到最接近的尺寸
    """
    original_aspect = width / height
    best_size = ALLOWED_SIZES[0]
    min_diff = float("inf")

    for w, h in ALLOWED_SIZES:
        target_aspect = w / h
        # 比较长宽比的差异
        diff = abs(original_aspect - target_aspect)
        if diff < min_diff:
            min_diff = diff
            best_size = (w, h)
    
    return best_size

def process_and_encode_image(image_path):
    """
    读取图片 -> 调整为固定尺寸 -> 转 Base64
    """
    if not os.path.exists(image_path):
        print(f"❌ 错误: 找不到文件 {image_path}")
        sys.exit(1)

    try:
        # 1. 打开图片
        img = Image.open(image_path).convert("RGB")
        original_w, original_h = img.size
        
        # 2. 找到最匹配的固定尺寸
        target_w, target_h = get_closest_size(original_w, original_h)
        
        # 3. 只有尺寸不同时才调整
        if (original_w, original_h) != (target_w, target_h):
            print(f"🔧 正在调整尺寸: {original_w}x{original_h} -> {target_w}x{target_h}")
            # 使用 LANCZOS 算法保证缩放质量
            img = img.resize((target_w, target_h), Image.Resampling.LANCZOS)
        else:
            print(f"✅ 尺寸已符合标准: {original_w}x{original_h}")

        # 4. 转为 Base64
        buffer = io.BytesIO()
        img.save(buffer, format="PNG") # 统一转为 PNG 发送
        img_bytes = buffer.getvalue()
        encoded_string = base64.b64encode(img_bytes).decode('utf-8')
        return encoded_string

    except Exception as e:
        print(f"❌ 图片处理失败: {e}")
        sys.exit(1)

def cancel_task(task_id):
    """发送取消指令"""
    try:
        requests.post(f"{API_URL}/cancel/{task_id}")
        print(f"\n🚫 已发送取消指令，任务 {task_id} 将被终止。")
    except Exception as e:
        print(f"取消失败: {e}")

def main():
    # 1. 准备数据 (使用新的处理函数)
    print(f"📤 正在处理并上传图片: {IMAGE_PATH} ...")
    b64_img = process_and_encode_image(IMAGE_PATH)
    
    payload = {
        "prompt": PROMPT,
        "image_base64": b64_img,
        "num_inference_steps": 8,
        "guidance_scale": 1.5,
        "seed": -1 
    }

    # 2. 提交任务
    try:
        response = requests.post(f"{API_URL}/edit", json=payload)
        response.raise_for_status()
        data = response.json()
        task_id = data["task_id"]
        print(f"✅ 任务提交成功! ID: {task_id}")
    except Exception as e:
        print(f"❌ 提交任务失败，请检查 API 服务是否开启: {e}")
        return

    # 3. 轮询状态
    print("⏳ 等待生成中 (按 Ctrl+C 可取消)...")
    start_time = time.time()
    
    try:
        while True:
            time.sleep(1)
            
            status_res = requests.get(f"{API_URL}/status/{task_id}")
            status_data = status_res.json()
            status = status_data["status"]
            msg = status_data.get("message", "")

            sys.stdout.write(f"\r[{status.upper()}] {msg}   ")
            sys.stdout.flush()

            if status == "completed":
                print("\n")
                result = status_data.get("result", {})
                image_url = result.get("image_url")
                seed = result.get("seed")
                
                print("="*30)
                print(f"🎉 生成成功！耗时: {time.time() - start_time:.1f}s")
                print(f"🔗 图片链接: {image_url}")
                print(f"🎲 Seed: {seed}")
                print("="*30)
                break
            
            elif status == "failed":
                print("\n❌ 任务执行失败，请检查 Worker 日志。")
                break
                
            elif status == "canceled":
                print("\n🚫 任务已被取消。")
                break

    except KeyboardInterrupt:
        print("\n\n⚠️ 检测到用户中断，正在尝试取消远程任务...")
        cancel_task(task_id)

if __name__ == "__main__":
    main()