# LLM Provider 与路由

## 默认行为

LLM 默认关闭。`RuleRouter` 始终先运行，能够匹配的本地命令不会进入 Provider，因此时间、应用、文件、系统、网页搜索和待办等明确命令保持零 Token。

```text
用户输入
  → RuleRouter
  ├─ matched → SafetyGuard → Skill
  └─ unmatched → LLMRouter（仅启用后）
                  ├─ use_skill → SafetyGuard → Skill
                  └─ chat → 返回普通回答
```

每条未知指令最多进行一次 LLM 调用，不使用 ReAct 循环。

## Ollama

先启动 Ollama 并准备模型，例如：

```powershell
ollama pull qwen3
```

复制 `.env.example` 为 `.env`，设置：

```dotenv
JARVIS_LLM_ENABLED=true
JARVIS_LLM_PROVIDER=ollama
JARVIS_LLM_MODEL=qwen3
JARVIS_LLM_BASE_URL=http://localhost:11434
```

Ollama Provider 调用 `/api/chat`，关闭流式输出和模型思考模式，并要求 JSON 格式，避免路由任务浪费输出 Token。

## OpenAI-compatible

```dotenv
JARVIS_LLM_ENABLED=true
JARVIS_LLM_PROVIDER=openai_compatible
JARVIS_LLM_MODEL=your-model
JARVIS_LLM_BASE_URL=https://your-provider.example/v1
OPENAI_API_KEY=your-secret
```

`base_url` 应指向 API 的 `v1` 根路径，不要包含 `/chat/completions`。API Key 只从 `api_key_env` 指定的环境变量读取，不写入 YAML。

## 结构化返回

模型只能返回：

```json
{
  "action": "use_skill",
  "skill": "time_skill",
  "parameters": {
    "operation": "timer",
    "seconds": 60
  },
  "confidence": 0.95,
  "reply": null
}
```

或者：

```json
{
  "action": "chat",
  "skill": null,
  "parameters": {},
  "confidence": 0.9,
  "reply": "普通问题的回答"
}
```

返回结果经过 Pydantic 严格校验。以下情况不会执行 Skill：

- JSON 无效
- 字段缺失或包含未知字段
- Skill 未注册
- 置信度低于阈值
- 参数试图注入 `confirmed`
- Provider 请求失败

即使 Skill 由 LLM 选择，仍必须经过 `SkillRegistry` 和 `SafetyGuard`。

## Token 控制

- Prompt 只包含当前输入、最近配置轮数和 Skill 的一句话说明/参数格式。
- 不发送 Skill 源代码或完整文档。
- 默认最近 2 轮。
- 使用 `max_input_tokens` 的保守字符预算裁剪历史。
- 默认最大输出 500 Token。
- 普通请求最多一次 LLM 调用。
- Token 使用量写入日志，但 Prompt 和 API Key 不写入日志。

## 本地对话上下文

仅 LLM 普通问答会写入 `conversation_messages` 表。本地 Skill 命令不会进入 LLM 对话历史。上下文保存在 `data/jarvis.db`，不会上传全部历史。
