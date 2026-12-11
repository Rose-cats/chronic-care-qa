# 面向常见慢性病的智能问诊辅助系统

慢病科普问答平台。可查询症状、检查、治疗药物、饮食、长期管理和预防。

| 领域 | 收录病种 |
| --- | --- |
| 心血管 | 原发性高血压、冠心病、慢性心力衰竭、心房颤动 |
| 内分泌与代谢 | 2 型糖尿病、高胆固醇血症、痛风、甲状腺功能减退、肥胖症 |
| 呼吸 | 哮喘、慢阻肺 |
| 肾脏与消化 | 慢性肾病、慢性乙肝、胃食管反流病 |
| 骨骼与免疫 | 骨质疏松、类风湿关节炎、银屑病 |

每条证据附原始来源。国内食养和基层服务资料使用国家卫生健康委文件，其他主题引用专业指南及公共卫生机构科普资料。用药条目可按药品和剂型查询说明书中的服药时间、给药频次和适用剂量。当前剂量条目对应美国 DailyMed 所载的具体制剂。个人诊断与用药调整由医生或药师评估。

## 前后端分离启动（DeepSeek + Neo4j）

前端默认运行在 `127.0.0.1:5173`，后端 API 默认运行在 `127.0.0.1:8000`。问答后端调用 DeepSeek 进行证据编排，问答和独立图谱页均从 Neo4j 查询关系。前端只使用公开的 API 地址。

在项目根目录安装后端依赖。已有 `.venv` 时直接执行安装命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

首次获取项目时，把 `.env.example` 复制为 `.env`。打开项目根目录下的 `.env`，填入 `LLM_API_KEY` 和 `NEO4J_PASSWORD`。默认模型为 `deepseek-flash`，Neo4j 使用本机 Bolt 端口和 `neo4j` 数据库。已有实例使用自定义用户、数据库名或端口时，在 `.env` 中修改对应字段。配置格式为每行一个 `KEY=value`，支持整行注释。同名系统环境变量优先。

启动本机已安装的 Neo4j。Windows 安装路径为 `D:\neo4j-community-2025.09.0` 时，可以在一个 PowerShell 窗口运行：

```powershell
& "D:\neo4j-community-2025.09.0\bin\neo4j.bat" console
```

Neo4j 启动后，在第二个 PowerShell 窗口进入项目目录。首次运行或知识数据更新时导入图谱，导入成功后启动后端：

```powershell
.\.venv\Scripts\python.exe -X utf8 graph.py --env-file
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe -X utf8 app.py --api-only
}
```

导入会更新目标数据库中这个项目的 `chronic-v1` 数据切片。已经导入时，直接执行 `app.py --api-only` 对应的命令即可。

在第三个 PowerShell 窗口进入项目目录，启动前端：

```powershell
python -X utf8 frontend.py
```

打开 [前端首页](http://127.0.0.1:5173)。图谱页应显示 Neo4j 数据来源。提交示例问题后，模型调用成功且输出通过校验时，回答上方会显示 `API 证据编排（deepseek-flash）`。后端端口变化时，用前端的 `--api-origin` 指定新地址。前端端口变化时，同步修改 `.env` 中的 `FRONTEND_ORIGIN` 并重启后端。

## 1. 本地演示

使用 Python 3.11 或 3.12，在项目目录打开 PowerShell。基础模式可离线运行，无须安装第三方库。

```powershell
python -X utf8 app.py
```

打开 [本机问答页](http://127.0.0.1:8765)。可以先问“糖尿病有什么症状？”，再问“那要查哪些指标？”。页面保留当前对话，用 Markdown 展示带来源链接的回答，并在右栏显示所选回答对应的证据。点击“新对话”可清空当前记录和追问上下文。刷新页面也会清空记录。按 Ctrl+C 结束服务。端口冲突时运行 `python -X utf8 app.py --port 8766`。

页面顶部显示图谱后端。回答上方显示“证据摘要”“API 证据编排”或“Qwen 证据编排”。收到并校验模型返回后显示对应的模型模式。

点击顶部的「知识图谱」可直接浏览知识库的全部实体和关系。配置 Neo4j 后，图谱页从 Neo4j 读取节点和关系。点击节点可展开相关证据并访问原始来源。

- **疾病专题**支持按疾病名或别名搜索。进入疾病后可按症状、检查、饮食等主题浏览带出处的资料，并从主题生成可编辑的问题。
- **问答与图谱联动**支持从回答进入只含已引用关系的图谱。图谱节点可打开对应疾病专题，也可把节点名称带入问答输入框。
- **逐条引用定位**支持点击回答中的证据编号，展开本轮对应的片段，并从侧栏访问原文。
- **知识对照**支持选择两种疾病或两个检查项目，按相同主题并排阅读各自的证据。

## 2. Neo4j、PDF 与大模型

### 2.1 云端 API

使用支持 OpenAI 兼容 Chat Completions 的服务。填写服务商提供的基础地址、模型名与密钥。程序自动在基础地址后添加 /chat/completions。以阿里云百炼为例，地址与 API Key 所属地域要一致。下例中的 workspace-id 替换为控制台显示的业务空间 ID。云端调用会把问题和检索证据发送到配置的服务商，课堂演示请使用示例问题。

```powershell
$env:LLM_BASE_URL = "https://workspace-id.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
$env:LLM_MODEL = "qwen-plus"
$apiKey = Read-Host "输入 API Key" -AsSecureString
$env:LLM_API_KEY = [pscredential]::new("api", $apiKey).GetNetworkCredential().Password
python -X utf8 app.py
```

打开页面并点击示例，查看回答上方是否显示“API 证据编排”。API 模式可搭配本地图谱运行，无需安装额外 Python 包。要启用 Neo4j 和 PDF，继续按下一节配置，并改用虚拟环境中的 Python 启动。云端配置优先于 Ollama 配置。

### 2.2 Neo4j 与 PDF

准备正在运行的 Docker。操作均在项目根目录执行。首次安装依赖和拉取数据库镜像需要联网。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-full.txt
$env:NEO4J_PASSWORD = Read-Host "设置本地 Neo4j 密码，至少 8 字符"
docker compose up -d
docker compose logs -f neo4j
```

看到 Neo4j 已启动的日志后按 Ctrl+C 退出日志跟踪。保持同一个 PowerShell 窗口，执行：

```powershell
$env:NEO4J_URI = "bolt://127.0.0.1:7687"
.\.venv\Scripts\python.exe -X utf8 graph.py
$env:CLINIC_PDF = "data/慢病科普证据册.pdf"
.\.venv\Scripts\python.exe -X utf8 app.py
```

打开 [Neo4j Browser](http://127.0.0.1:7474)，用用户 `neo4j` 和刚设置的密码登录，执行以下查询查看范围受限的真实图谱：

```cypher
MATCH p=(d:ChronicEntity {dataset:'chronic-v1', id:'t2'})-[r]->(n)
RETURN p
```

重新运行 `graph.py` 会在单一事务中替换 `ChronicEntity` 标签下属于 `chronic-v1` 的数据切片。既有数据库卷会保留原密码。关停容器使用 `docker compose down`。

### 2.3 可选的 Ollama

需要离线模型时，启动 Ollama，执行 `ollama pull qwen2.5:0.5b`，设置 `$env:OLLAMA_MODEL = "qwen2.5:0.5b"`，再启动应用。使用另一个 PowerShell 窗口可避免继承此前在旧窗口配置的云端 API 环境变量。设置 `OLLAMA_URL` 可指定自定义 Ollama 端点。

## 3. 测试与验收

```powershell
python -X utf8 -m unittest discover -s tests -v
python -X utf8 evaluate.py
```

指标口径见书稿。明细写入 `results/evaluation.json`。使用完整模式评测时，在同一窗口设置相应环境变量，并用虚拟环境的 Python 运行。用于提交的本地实测记录可以先复制保留。脚本 `scripts/capture.cjs` 可用 Node.js、Playwright 与本机 Edge 生成运行截图。

## 4. 文件索引

| 路径 | 用途 |
|---|---|
| `data/*.tsv`、`data/sources.json` | 实体、关系、逐条证据和来源链接 |
| `data/慢病科普证据册.pdf`、`pdf_corpus.py` | 可抽取 PDF 语料和证据一致性校验 |
| `graph.py`、`compose.yaml` | 本地图谱、Neo4j 导入与参数化查询 |
| `retrieval.py`、`clinic.py` | 中文特征、余弦检索、意图约束与问答编排 |
| `generation.py` | 模型提示词、JSON 校验与摘要回退 |
| `app.py`、`web/` | 本地 HTTP 接口与 Web 界面 |
| `tests/`、`evaluate.py`、`results/` | 回归用例、评测程序和实测材料 |
| `docs/` | 课程书稿与组员讲解稿 |

## 5. 数据更新

当前图谱有 50 种疾病、337 个节点（8 类）和 398 条关系（11 类），配有 226 条证据及 128 个来源条目。扩展部分由项目内 `data/medlineplus_topics.json` 的 2026 年 12 月 10 日 MedlinePlus 快照选取 32 个主题，整理为中文科普证据。新增节点、关系和证据已写入正式数据文件，不需要额外加载主题快照。

新增知识时，先阅读原始资料并记录可定位的出处。给片段分配唯一编号，更新实体、关系和证据 TSV，校验图谱边的证据编号，重新生成 PDF 语料后复测。网页和模型侧都以证据编号关联来源。当前将“高血脂”作为宽泛入口，知识库在这一分支重点覆盖高胆固醇与 LDL-C。
