# XHS AI Publisher - 小红书AI自动发布助手

自动分析小红书热门趋势，AI 生成原创图文，按设定时间自动发布。

## 快速开始

### 1. 安装

```bash
python -m venv venv
venv\Scripts\activate          # Windows
pip install -e .
playwright install chromium
```

### 2. 配置

编辑 `config.yaml`，填入关键信息：

```yaml
# 小红书登录凭证（必填）
xhs:
  cookie: "your_cookie_here"

# AI 接口（必填）
ai:
  api_key: "sk-xxx"
  base_url: "https://api.openai.com/v1"
  model: "gpt-4o"
```

其他配置都有默认值，可直接使用。

### 3. 运行

```bash
# 连续模式：持续运行，按时间自动发布
python -m xhs_ai_publisher start

# 单次模式：立即执行一次（只生成不发布）
python -m xhs_ai_publisher once
```

## 命令说明

| 命令 | 作用 |
|------|------|
| `start` | 持续运行，自动生成 + 按时间发布 |
| `once` | 立即执行一次，生成内容但不发布 |
| `preview` | 预览已生成内容的 HTML 页面 |
| `init` | 重新生成配置文件模板 |

## 配置说明

### 必填项

```yaml
xhs:
  cookie: "..."              # 浏览器登录后，从 Network 请求头复制

ai:
  api_key: "sk-xxx"          # OpenAI / DeepSeek / 百炼等 API Key
  base_url: "https://..."    # 接口地址
  model: "gpt-4o"            # 模型名
  temperature: 0.7           # 创作随机性
  max_tokens: 4096           # 最大输出长度
```

### 选填项

```yaml
scraper:
  keywords:                  # 要抓取的热门关键词
    - "美食探店"

content_gen:
  style: "种草风"            # 内容风格
  daily_post_limit: 3        # 每天生成篇数
  output_dir: "output"       # 内容输出目录

publisher:
  auto_publish: false        # false=仅生成审核, true=自动发布
```

> 建议先关闭 `auto_publish`（设为 false），确认 AI 生成内容满意后再开启。

## AI 接口配置示例

支持所有 OpenAI 兼容接口，修改 `ai` 段即可：

```yaml
# DeepSeek
ai:
  base_url: "https://api.deepseek.com/v1"
  model: "deepseek-chat"

# 阿里百炼（DashScope）
ai:
  base_url: "https://dashscope.aliyuncs.com/compatible-mode/v1"
  model: "qwen-plus"
```

## 图片生成

支持多种图片生成后端，在 `content_gen` 中配置：

| 后端 | `image_base_url` | 说明 |
|------|-----------------|------|
| 魔搭 ModelScope | `https://api-inference.modelscope.cn/` | 需额外申请 API Key |
| 硅基流动 SiliconFlow | `https://api.siliconflow.cn/v1` | 需额外申请 API Key |
| OpenAI | 留空（复用 `ai.base_url`） | 使用主 AI 的图片能力 |
| 禁用 | `image_model: "none"` | 仅生成文字 |

```yaml
content_gen:
  image_style: "photorealistic, natural lighting"
  image_model: "model-name"
  image_api_key: "sk-xxx"         # 默认复用 ai.api_key
  image_base_url: "https://..."   # 默认复用 ai.base_url
```
