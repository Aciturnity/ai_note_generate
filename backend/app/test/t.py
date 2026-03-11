import requests
import base64
import time
import sys
import os
import io
from PIL import Image, ImageOps # 引入 ImageOps 处理旋转

# ================= 配置 =================
API_URL = "http://47.112.108.141:9000"
IMAGE_PATH = r"D:\Users\Desktop\图片\微信截图_20250812093644.png"
PROMPT = "馒头换成蛋糕"

ALLOWED_SIZES = [
    (1024, 1024), (1280, 720), (720, 1280),(960, 1280), (1280, 960)
]
# =======================================

def process_and_encode_image(image_path):
    """
    智能处理图片：修复旋转 -> 找最佳尺寸 -> 居中裁剪(不拉伸) -> 转Base64
    """
    if not os.path.exists(image_path):
        print(f"❌ 错误: 找不到文件 {image_path}")
        sys.exit(1)

    try:
        # 1. 打开图片并处理 EXIF 旋转 (关键!)
        img = Image.open(image_path)
        img = ImageOps.exif_transpose(img) # 自动修正手机照片的旋转
        img = img.convert("RGB")
        
        orig_w, orig_h = img.size
        
        # 2. 寻找最接近的纵横比
        best_size = ALLOWED_SIZES[0]
        min_diff = float("inf")
        orig_ratio = orig_w / orig_h

        for w, h in ALLOWED_SIZES:
            target_ratio = w / h
            diff = abs(orig_ratio - target_ratio)
            if diff < min_diff:
                min_diff = diff
                best_size = (w, h)
        
        target_w, target_h = best_size

        # 3. 智能调整尺寸 (居中裁剪，不拉伸变形)
        if (orig_w, orig_h) != (target_w, target_h):
            print(f"🔧 原始: {orig_w}x{orig_h} -> 目标: {target_w}x{target_h}")
            
            # 算法：先等比缩放覆盖目标区域，再居中裁剪
            # 计算缩放比例，取 max 保证填满目标区域
            scale = max(target_w / orig_w, target_h / orig_h)
            new_w = int(orig_w * scale)
            new_h = int(orig_h * scale)
            
            # 第一步：等比缩放
            img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)
            
            # 第二步：计算居中裁剪坐标
            left = (new_w - target_w) // 2
            top = (new_h - target_h) // 2
            right = left + target_w
            bottom = top + target_h
            
            img = img.crop((left, top, right, bottom))
            print(f"✂️ 已进行等比缩放并居中裁剪")
        else:
            print(f"✅ 尺寸完美匹配，无需调整")

        # 4. 转 Base64
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode('utf-8')

    except Exception as e:
        print(f"❌ 图片处理失败: {e}")
        sys.exit(1)

# ... (main 函数保持不变) ...
def cancel_task(task_id):
    """发送取消指令"""
    try:
        requests.post(f"{API_URL}/cancel/{task_id}")
        print(f"\n🚫 已发送取消指令，任务 {task_id} 将被终止。")
    except Exception as e:
        print(f"取消失败: {e}")

def main():
    print(f"📤 正在处理并上传图片: {IMAGE_PATH} ...")
    b64_img = process_and_encode_image(IMAGE_PATH)
    
    payload = {
        "prompt": PROMPT,
        "image_base64": b64_img,
        "num_inference_steps": 8,
        "guidance_scale": 1.5,
        "seed": -1 
    }

    try:
        response = requests.post(f"{API_URL}/edit", json=payload)
        response.raise_for_status()
        data = response.json()
        task_id = data["task_id"]
        print(f"✅ 任务提交成功! ID: {task_id}")
    except Exception as e:
        print(f"❌ 提交任务失败: {e}")
        return

    print("⏳ 等待生成中 (按 Ctrl+C 可取消)...")
    start_time = time.time()
    
    try:
        while True:
            time.sleep(1)
            status_res = requests.get(f"{API_URL}/status/{task_id}")
            status_data = status_res.json()
            status = status_data["status"]
            
            sys.stdout.write(f"\r[{status.upper()}] {status_data.get('message', '')}   ")
            sys.stdout.flush()

            if status == "completed":
                print(f"\n🎉 成功! URL: {status_data['result']['image_url']}")
                break
            elif status in ["failed", "canceled"]:
                print(f"\n❌ 结束: {status}")
                break

    except KeyboardInterrupt:
        print("\n⚠️ 中断，正在取消...")
        cancel_task(task_id)

if __name__ == "__main__":
    main()