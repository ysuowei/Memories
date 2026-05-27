# AI Agent高相关记忆系统设计方案

用户要设计 Agent 系统，核心需求是将 AI 会话记录自动存入知识库，为后续可能的检索、分析等操作提供基础信息。

我计划实现每次新询问从知识库检索高相关历史信息注入 prompt，解决长会话上下文窗口限制及无关信息干扰问题。还将设计完整系统架构，包括整体架构图、核心模块划分、数据流转流程及技术栈选型。核心模块方面，会话记录处理模块负责会话分段结构化等；知识库构建与管理模块涉及向量数据库选型等；语义检索与过滤模块采用多阶段检索等策略；Prompt 工程与注入模块设计记忆注入模板等；记忆增强 Agent 核心实现记忆检索触发等功能。

# AI Agent 高相关记忆系统设计方案

## 一、系统核心目标与设计原则

### 核心目标

解决传统 LLM 上下文窗口有限、长会话信息丢失、无关历史干扰回答质量的问题，构建一个**自动存储 \- 智能检索 \- 精准注入**的闭环记忆系统。让 Agent 能够像人类一样，只调取与当前问题高度相关的历史信息，而非全部会话记录。

### 核心设计原则

1. **相关性优先**：只注入与当前查询语义相似度≥阈值的历史信息

2. **分层记忆**：短期记忆（实时会话）\+ 中期记忆（近期会话）\+ 长期记忆（提炼后的知识）

3. **增量更新**：会话记录实时增量入库，无需全量重建索引

4. **可解释性**：支持查看每次检索到的记忆片段及其评分

5. **可扩展性**：支持多用户、多会话、多知识库隔离

## 二、整体系统架构

```Plain Text
┌─────────────────────────────────────────────────────────────┐
│                      用户交互层                              │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐      │
│  │  Web/APP端  │    │  API接口    │    │  管理后台   │      │
│  └─────────────┘    └─────────────┘    └─────────────┘      │
└───────────────────────────┬─────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────┐
│                      Agent核心层                             │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐      │
│  │ 会话管理器  │───▶│ 记忆检索器  │───▶│ LLM推理引擎 │      │
│  └─────────────┘    └─────────────┘    └─────────────┘      │
│         │                   ▲                  │            │
│         │                   │                  │            │
│         └───────────────────┼──────────────────┘            │
│                             │                                │
└───────────────────────────┬─────────────────────────────────┘
                            │
┌───────────────────────────▼─────────────────────────────────┐
│                      知识库层                                │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐      │
│  │ 向量数据库  │    │ 关系数据库  │    │ 知识图谱    │      │
│  └─────────────┘    └─────────────┘    └─────────────┘      │
└─────────────────────────────────────────────────────────────┘
```

## 三、核心模块详细设计

### 1\. 会话记录处理模块

负责将原始会话记录转化为可检索的结构化记忆单元，是整个系统的基础。

#### 1\.1 会话分段与结构化

- **分段策略**：按自然轮次分段，每轮包含`用户提问\+AI回答`为一个完整记忆单元

- **结构化字段**：

    ```json
    {
      "memory_id": "uuid",
      "user_id": "用户唯一标识",
      "session_id": "会话唯一标识",
      "turn_id": "轮次编号",
      "timestamp": "创建时间戳",
      "user_query": "用户原始提问",
      "ai_response": "AI原始回答",
      "summary": "该轮对话的简短摘要(由LLM生成)",
      "entities": ["提取的关键实体", "人名", "地名", "产品名"],
      "topics": ["对话主题标签"],
      "importance_score": 0.85, // 重要性评分(0-1)
      "embedding": [0.123, 0.456, ...] // 向量嵌入
    }
    ```

#### 1\.2 重要性评分机制

自动评估每条记忆的重要程度，检索时优先返回高重要性的相关记忆：

- **基础评分**：用户明确要求记住的内容 \+ 1\.0 分

- **实体密度**：包含 3 个以上关键实体 \+ 0\.3 分

- **情感强度**：包含强烈情感表达 \+ 0\.2 分

- **时间衰减**：超过 30 天的记忆每天衰减 0\.01 分

- **人工标记**：用户手动标记为重要 \+ 0\.5 分

#### 1\.3 增量处理流程

1. 每完成一轮对话，自动触发记忆处理

2. 调用 LLM 生成该轮对话的摘要、提取实体和主题

3. 计算重要性评分

4. 生成向量嵌入

5. 同时写入向量数据库和关系数据库

### 2\. 语义检索与过滤模块

这是系统的核心，决定了记忆的相关性和准确性。采用**多阶段检索 \+ 重排序**的架构。

#### 2\.1 多阶段检索策略

|阶段|目标|方法|召回数量|
|---|---|---|---|
|粗召回|快速找到所有可能相关的记忆|向量相似度检索 \(余弦相似度\)|50\-100 条|
|精排|精确计算相关性，过滤低质量结果|交叉编码器 \(Cross\-Encoder\) 重排序|10\-20 条|
|过滤|去除冗余、冲突和过时信息|规则过滤 \+ LLM 判断|3\-8 条|

#### 2\.2 检索触发条件

- **自动触发**：每次用户提问时自动执行检索

- **条件触发**：当用户提问中包含以下关键词时增强检索：

    - \&\#34;记得\&\#34;、\&\#34;之前\&\#34;、\&\#34;上次\&\#34;、\&\#34;我们说过\&\#34;

    - 历史对话中出现过的实体

- **手动触发**：用户明确要求 \&\#34;查看历史记录\&\#34;

#### 2\.3 相关性过滤规则

1. **相似度阈值**：余弦相似度 \&lt; 0\.6 的直接过滤

2. **时间过滤**：超过 1 年的记忆除非相似度 \&gt; 0\.85 否则过滤

3. **冗余过滤**：内容相似度 \&gt; 0\.9 的多条记忆只保留最新的一条

4. **冲突过滤**：对于同一问题的不同回答，只保留最新的正确回答

5. **上下文过滤**：已经在当前会话中出现过的记忆不再重复注入

### 3\. 记忆注入与 Prompt 工程模块

将检索到的相关记忆以最优方式注入到 LLM 的 prompt 中，最大化利用上下文窗口。

#### 3\.1 记忆注入模板

```Plain Text
【系统提示】
你是一个拥有长期记忆的AI助手。请基于以下历史对话信息回答用户的问题。
如果历史信息中没有相关内容，请直接回答，不要编造信息。
如果历史信息与当前问题冲突，以最新的信息为准。

【相关历史记忆】
{% for memory in retrieved_memories %}
[时间：{{memory.timestamp}}]
用户：{{memory.user_query}}
助手：{{memory.ai_response}}
{% endfor %}

【当前问题】
{{user_query}}

【你的回答】
```

#### 3\.2 动态上下文管理

- **窗口自适应**：根据 LLM 的最大上下文窗口动态调整注入的记忆数量

- **优先级排序**：按 \&\#34;相关性评分 × 重要性评分\&\#34; 从高到低排序

- **截断策略**：当记忆内容过长时，优先保留摘要，再保留完整内容

- **token 计数**：实时计算注入内容的 token 数，确保不超过窗口限制

### 4\. 知识库管理模块

负责知识库的维护、更新和优化。

#### 4\.1 分层知识库设计

|记忆层级|存储位置|保留时间|内容特点|检索频率|
|---|---|---|---|---|
|短期记忆|内存缓存|1 小时|当前会话的完整记录|最高|
|中期记忆|向量数据库|3 个月|所有结构化记忆单元|高|
|长期记忆|向量数据库 \+ 知识图谱|永久|提炼后的核心知识|中|
|归档记忆|冷存储|永久|超过 1 年的低重要性记忆|低|

#### 4\.2 记忆提炼与合并

- **定期任务**：每天凌晨自动运行记忆提炼任务

- **提炼逻辑**：将同一主题下的多条相关记忆合并为一条更简洁的知识条目

- **知识图谱构建**：提取记忆中的实体和关系，构建知识图谱，支持关系检索

## 四、技术栈选型

### 核心技术栈

|模块|推荐技术|备选技术|说明|
|---|---|---|---|
|Agent 框架|LangChain v0\.2|LlamaIndex|LangChain 生态更成熟，文档更丰富|
|向量数据库|Milvus 2\.4|Chroma \(本地\), Pinecone \(云\)|Milvus 支持分布式部署，性能最好|
|关系数据库|PostgreSQL 16|MySQL|存储结构化元数据和用户信息|
|嵌入模型|BGE\-m3|OpenAI Embeddings, M3E|BGE\-m3 中文效果最好，支持多语言|
|重排序模型|BGE\-reranker\-v2\-m3|CrossEncoder|大幅提升检索精度|
|LLM|Qwen2\.5\-7B/14B|GPT\-4o, Claude 3 Opus|本地部署优先 Qwen2\.5，云服务优先 GPT\-4o|
|缓存|Redis 7|Memcached|缓存短期记忆和热门检索结果|

### 部署架构

- **单机部署**：适合个人和小团队使用，Chroma\+SQLite \+ 本地 LLM

- **分布式部署**：适合企业级使用，Milvus 集群 \+ PostgreSQL\+Redis\+LLM 服务集群

- **云原生部署**：Kubernetes\+Docker，支持弹性伸缩

## 五、核心代码实现示例

以下是基于 LangChain\+Milvus 的最小可运行示例：

```python
from langchain_core.documents import Document
from langchain_milvus import Milvus
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_core.runnables import RunnablePassthrough
from transformers import AutoModelForSequenceClassification, AutoTokenizer
import torch

# 1. 初始化模型和数据库
embeddings = HuggingFaceEmbeddings(model_name="BAAI/bge-m3")
vector_store = Milvus(
    embedding_function=embeddings,
    connection_args={"uri": "./milvus.db"},
    collection_name="agent_memory"
)

# 初始化重排序模型
reranker_tokenizer = AutoTokenizer.from_pretrained("BAAI/bge-reranker-v2-m3")
reranker_model = AutoModelForSequenceClassification.from_pretrained("BAAI/bge-reranker-v2-m3")

# 2. 重排序函数
def rerank(query, docs, top_k=5):
    pairs = [[query, doc.page_content] for doc in docs]
    with torch.no_grad():
        inputs = reranker_tokenizer(pairs, padding=True, truncation=True, return_tensors='pt', max_length=512)
        scores = reranker_model(**inputs).logits.view(-1, ).float()
    
    # 按分数排序
    ranked_docs = sorted(zip(docs, scores), key=lambda x: x[1], reverse=True)
    return [doc for doc, score in ranked_docs[:top_k] if score > 0.6]

# 3. 保存会话记录到知识库
def save_conversation(user_query, ai_response, user_id="default", session_id="default"):
    # 生成记忆单元
    memory_content = f"用户：{user_query}\n助手：{ai_response}"
    doc = Document(
        page_content=memory_content,
        metadata={
            "user_id": user_id,
            "session_id": session_id,
            "timestamp": torch.cuda.Event(enable_timing=True).elapsed_time()
        }
    )
    
    # 存入向量数据库
    vector_store.add_documents([doc])
    return doc.id

# 4. 构建检索链
def format_docs(docs):
    return "\n\n".join(f"[历史记录]\n{doc.page_content}" for doc in docs)

retriever = vector_store.as_retriever(search_kwargs={"k": 20})

# 5. 构建带记忆的Agent链
prompt = ChatPromptTemplate.from_template("""
你是一个拥有长期记忆的AI助手。请基于以下历史对话信息回答用户的问题。
如果历史信息中没有相关内容，请直接回答，不要编造信息。

【相关历史记忆】
{context}

【当前问题】
{question}

【你的回答】
""")

# 这里替换为你的LLM
from langchain_community.llms import Ollama
llm = Ollama(model="qwen2.5:14b")

rag_chain = (
    {"context": retriever | rerank | format_docs, "question": RunnablePassthrough()}
    | prompt
    | llm
    | StrOutputParser()
)

# 6. 使用示例
if __name__ == "__main__":
    # 保存一些历史对话
    save_conversation("我叫张三，今年25岁", "你好张三，很高兴认识你！")
    save_conversation("我在字节跳动工作，是一名程序员", "哇，字节跳动是一家很棒的公司，程序员很厉害！")
    
    # 提问测试
    response = rag_chain.invoke("你好，你还记得我叫什么名字吗？我在哪里工作？")
    print(response)
    # 预期输出：你好张三，我记得你叫张三，今年25岁，在字节跳动工作，是一名程序员。
```

## 六、性能优化与进阶功能

### 6\.1 性能优化策略

1. **缓存热门检索结果**：将高频查询的检索结果缓存到 Redis，有效期 1 小时

2. **批量索引构建**：非实时会话采用批量索引，提升写入性能

3. **向量量化**：使用 FP16 或 INT8 量化向量，减少存储空间和检索时间

4. **分库分表**：按用户 ID 分库，按时间分表，提升大规模数据下的检索性能

### 6\.2 进阶功能

1. **多用户多会话隔离**：检索时自动过滤非当前用户的记忆

2. **主动记忆更新**：当用户纠正 AI 的错误回答时，自动标记旧回答为过时

3. **记忆可视化**：在管理后台展示用户的记忆图谱和检索历史

4. **跨会话知识迁移**：支持将一个会话中的知识迁移到另一个会话

5. **记忆导出与导入**：支持用户导出自己的所有记忆数据

## 七、常见问题与解决方案

1. **检索到不相关的记忆**

    - 解决方案：提高相似度阈值，优化重排序模型，增加更多过滤规则

2. **重要记忆被遗漏**

    - 解决方案：优化重要性评分机制，增加实体匹配检索，支持手动标记重要记忆

3. **上下文窗口溢出**

    - 解决方案：实现动态上下文管理，优先保留高相关性和高重要性的记忆

4. **知识库越来越大，检索变慢**

    - 解决方案：实现分层记忆，定期归档低重要性记忆，使用分布式向量数据库

## 八、实施路线图

|阶段|时间|目标|核心功能|
|---|---|---|---|
|第一阶段|1\-2 周|最小可行产品|基本的会话存储、向量检索、记忆注入|
|第二阶段|3\-4 周|功能完善|重排序、重要性评分、多用户隔离|
|第三阶段|5\-6 周|性能优化|缓存、批量索引、量化优化|
|第四阶段|7\-8 周|进阶功能|知识图谱、记忆提炼、管理后台|

需要我把这个方案细化成一份**可直接执行的开发任务清单**，并补充**Docker 一键部署脚本**和**完整的 API 接口定义**吗？

> （注：文档部分内容可能由 AI 生成）
