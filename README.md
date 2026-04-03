# 大众球探（可上线基础版）

这个版本是可直接部署上线的全栈 MVP：

- 前端：`index.html`（上传、轻标注、能力值展示、公开参与榜单）
- 后端：`app.py`（FastAPI）
- 存储：`SQLite`（`scout.db`）+ 本地视频目录（`uploads/`）

## 1. 本地启动

```powershell
cd c:\Users\wyp\Desktop\cursor\working
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 8000
```

浏览器打开：

[http://localhost:8000](http://localhost:8000)

## 2. 外网临时访问（给普通网友）

如果你想立刻发链接给别人访问，直接运行：

```powershell
cd c:\Users\wyp\Desktop\cursor\working
.\start_public.ps1
```

终端会打印一个 `https://xxxx.lhr.life` 的链接，把这个链接发给别人即可。  
注意：这是临时隧道，你关闭终端后链接会失效。

如果你没有 PowerShell，只用 Python 也可以：

```bash
cd c:\Users\wyp\Desktop\cursor\working
python start_public.py
```

同样会在终端中打印 `https://xxxx.lhr.life` 外网链接。

## 3. 线上部署建议（长期稳定）

可以直接部署到 Render / Railway / Fly.io 等支持 Python 的平台。

### Render（推荐，稳定公网链接）

本项目已包含 `Dockerfile` 和 `render.yaml`，可直接部署：

1. 把项目上传到 GitHub（新建一个仓库）
2. 打开 [Render](https://render.com/) 并登录
3. 选择 `New +` -> `Blueprint`
4. 选择你的仓库，Render 会自动识别 `render.yaml` 创建服务
5. 部署完成后会得到固定网址（`https://xxxx.onrender.com`），这个网址外人可长期访问

启动命令：

```bash
uvicorn app:app --host 0.0.0.0 --port ${PORT}
```

## 4. 接口说明

- `POST /api/analyze`  
  上传视频并生成结果（会落库）
- `GET /api/feed`  
  获取公开参与榜单
- `GET /api/entry/{entry_id}`  
  获取单条记录详情

## 5. 当前版本边界

- 评分逻辑为“可解释规则模拟”，用于先上线收集用户数据和验证产品形态
- 后续可把 `build_scores()` 替换为真实视觉模型输出（关键点、跟踪、事件识别）
- 建议上线前补充：用户协议、隐私条款、违规内容处理机制
