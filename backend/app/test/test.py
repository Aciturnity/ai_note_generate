from backend.app.config.settings import settings
from volcenginesdkarkruntime import Ark


DEEPSEEK_API_KEY = settings.DEEPSEEK_API_KEY
ARK_API_KEY = settings.HUO_SHAN_FANG_ZHOU_API_KEY
BAILIAN_API_KEY = settings.BAI_LIAN_API_KEY
TENCENT_API_KEY = settings.TENCENT_API_KEY
KIMI_API_KEY = settings.KIMI_API_KEY

client = Ark(
    # The base URL for model invocation
    base_url="https://ark.cn-beijing.volces.com/api/v3",
    api_key=ARK_API_KEY,
    # 深度思考耗时更长，请设置更大的超时限制，推荐为1800 秒及以上
    timeout=1800,
)

# 创建一个对话请求
completion = client.chat.completions.create(
    # Replace with Model ID
    model = "deepseek-v3-2-251201",
    messages = [
        {"role": "user", "content": "我要是想将一篇小红书爆款笔记裂变出30篇出来， 有什么办法能避免同质化， 有足够的差异性"},
    ],
)

print(completion.choices[0].message.content)