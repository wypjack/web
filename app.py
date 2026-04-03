import hashlib
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
DB_PATH = BASE_DIR / "scout.db"
MAX_FILE_SIZE_MB = 200

UPLOAD_DIR.mkdir(exist_ok=True)

app = FastAPI(title="大众球探", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_db()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS entries (
            id TEXT PRIMARY KEY,
            nickname TEXT NOT NULL,
            position TEXT NOT NULL,
            mark_sec REAL,
            duration_sec REAL,
            file_name TEXT NOT NULL,
            file_path TEXT NOT NULL,
            result_json TEXT NOT NULL,
            is_public INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def hash_seed(text: str) -> int:
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16)


def seeded(seed: int, offset: int) -> float:
    digest = hashlib.md5(f"{seed}-{offset}".encode("utf-8")).hexdigest()
    return int(digest[:8], 16) / 0xFFFFFFFF


def clamp(v: int, low: int, high: int) -> int:
    return max(low, min(high, v))


def build_scores(seed: int, duration_sec: float, mark_sec: float, position: str) -> List[Tuple[str, int]]:
    d = max(20.0, min(720.0, duration_sec))
    m = mark_sec if mark_sec >= 0 else 8.0
    base = (d / 120.0) * 8.0 + (m / 30.0) * 4.0

    bias: Dict[str, Dict[str, int]] = {
        "控卫": {"pass": 8, "drive": 5, "shot": 2, "defend": 1},
        "分卫": {"pass": 2, "drive": 5, "shot": 8, "defend": 2},
        "小前": {"pass": 3, "drive": 4, "shot": 5, "defend": 5},
        "大前": {"pass": 1, "drive": 2, "shot": 3, "defend": 8},
        "中锋": {"pass": 1, "drive": 1, "shot": 2, "defend": 10},
    }.get(position, {"pass": 0, "drive": 0, "shot": 0, "defend": 0})

    speed = clamp(round(55 + base + seeded(seed, 1) * 30), 45, 99)
    burst = clamp(round(52 + base + seeded(seed, 2) * 32), 45, 99)
    dribble = clamp(round(50 + seeded(seed, 3) * 35 + bias["drive"]), 40, 99)
    shot = clamp(round(48 + seeded(seed, 4) * 40 + bias["shot"]), 38, 99)
    finish = clamp(round(50 + seeded(seed, 5) * 35 + bias["drive"]), 40, 99)
    pas = clamp(round(47 + seeded(seed, 6) * 35 + bias["pass"]), 38, 99)
    defend = clamp(round(50 + seeded(seed, 7) * 35 + bias["defend"]), 40, 99)
    rebound = clamp(round(45 + seeded(seed, 8) * 42 + (8 if position == "中锋" else 0)), 35, 99)
    stamina = clamp(round(52 + (d / 120.0) * 10 + seeded(seed, 9) * 24), 45, 99)
    iq = clamp(round(48 + seeded(seed, 10) * 38 + bias["pass"] / 2), 40, 99)

    return [
        ("速度", speed),
        ("爆发", burst),
        ("控球", dribble),
        ("投篮稳定", shot),
        ("终结", finish),
        ("传球组织", pas),
        ("防守", defend),
        ("篮板", rebound),
        ("体能", stamina),
        ("比赛阅读", iq),
    ]


def pick_templates(scores: List[Tuple[str, int]]) -> List[str]:
    m = dict(scores)
    templates = [
        ("持球突破手", m["控球"] * 0.35 + m["爆发"] * 0.3 + m["终结"] * 0.35),
        ("挡拆发起点", m["传球组织"] * 0.45 + m["比赛阅读"] * 0.35 + m["控球"] * 0.2),
        ("定点投射型", m["投篮稳定"] * 0.7 + m["比赛阅读"] * 0.3),
        ("无球切入型", m["速度"] * 0.4 + m["终结"] * 0.35 + m["体能"] * 0.25),
        ("防守工兵型", m["防守"] * 0.55 + m["体能"] * 0.2 + m["爆发"] * 0.25),
        ("冲击篮筐型", m["终结"] * 0.45 + m["爆发"] * 0.35 + m["速度"] * 0.2),
        ("全能连接点", m["比赛阅读"] * 0.3 + m["传球组织"] * 0.3 + m["防守"] * 0.2 + m["投篮稳定"] * 0.2),
        ("护框篮板型", m["防守"] * 0.4 + m["篮板"] * 0.45 + m["体能"] * 0.15),
    ]
    templates.sort(key=lambda x: x[1], reverse=True)
    return [templates[0][0], templates[1][0], templates[2][0]]


@app.on_event("startup")
def on_startup() -> None:
    init_db()


@app.get("/")
def home() -> FileResponse:
    return FileResponse(BASE_DIR / "index.html")


@app.post("/api/analyze")
async def analyze(
    video: UploadFile = File(...),
    nickname: str = Form("匿名球员"),
    position: str = Form("未填写"),
    mark_sec: float = Form(-1),
    duration_sec: float = Form(75),
    is_public: bool = Form(True),
):
    content = await video.read()
    if len(content) > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"文件过大，最大 {MAX_FILE_SIZE_MB}MB")
    if not video.filename:
        raise HTTPException(status_code=400, detail="视频文件名无效")

    suffix = os.path.splitext(video.filename)[1] or ".mp4"
    file_id = uuid.uuid4().hex
    safe_name = f"{file_id}{suffix}"
    file_path = UPLOAD_DIR / safe_name
    file_path.write_bytes(content)

    nickname = (nickname or "匿名球员").strip()[:30]
    position = (position or "未填写").strip()[:8]
    duration_sec = max(10.0, min(900.0, float(duration_sec or 75)))
    mark_sec = float(mark_sec) if mark_sec is not None else -1
    seed = hash_seed(f"{nickname}|{duration_sec}|{mark_sec}|{position}|{video.filename}")

    scores = build_scores(seed, duration_sec, mark_sec, position)
    templates = pick_templates(scores)
    avg_score = round(sum([v for _, v in scores]) / len(scores))
    sorted_scores = sorted(scores, key=lambda x: x[1])
    suggestion = f"建议优先提升：{sorted_scores[0][0]}、{sorted_scores[1][0]}"

    result = {
        "scores": [{"name": k, "value": v} for k, v in scores],
        "templates": templates,
        "average": avg_score,
        "suggestion": suggestion,
        "timeline": [
            "00:12 急停后加速突破",
            "00:27 持球观察后分球",
            "00:41 回防追身干扰",
            "01:03 弧顶投篮动作稳定",
        ],
    }

    entry_id = uuid.uuid4().hex[:12]
    created_at = datetime.now(timezone.utc).isoformat()
    conn = get_db()
    conn.execute(
        """
        INSERT INTO entries (id, nickname, position, mark_sec, duration_sec, file_name, file_path, result_json, is_public, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            entry_id,
            nickname,
            position,
            mark_sec,
            duration_sec,
            video.filename[:120],
            f"/uploads/{safe_name}",
            json.dumps(result, ensure_ascii=False),
            1 if is_public else 0,
            created_at,
        ),
    )
    conn.commit()
    conn.close()

    return {
        "entry_id": entry_id,
        "nickname": nickname,
        "position": position,
        "duration_sec": duration_sec,
        "mark_sec": mark_sec,
        "video_url": f"/uploads/{safe_name}",
        "created_at": created_at,
        "result": result,
    }


@app.get("/api/feed")
def feed(limit: int = 20):
    limit = max(1, min(limit, 100))
    conn = get_db()
    rows = conn.execute(
        """
        SELECT id, nickname, position, duration_sec, created_at, result_json
        FROM entries
        WHERE is_public=1
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    conn.close()

    data = []
    for r in rows:
        result = json.loads(r["result_json"])
        data.append(
            {
                "id": r["id"],
                "nickname": r["nickname"],
                "position": r["position"],
                "duration_sec": r["duration_sec"],
                "created_at": r["created_at"],
                "average": result.get("average"),
                "main_template": result.get("templates", ["未知"])[0],
            }
        )
    return {"items": data}


@app.get("/api/entry/{entry_id}")
def get_entry(entry_id: str):
    conn = get_db()
    row = conn.execute(
        """
        SELECT id, nickname, position, mark_sec, duration_sec, file_name, file_path, result_json, created_at
        FROM entries WHERE id=?
        """,
        (entry_id,),
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="记录不存在")

    return {
        "id": row["id"],
        "nickname": row["nickname"],
        "position": row["position"],
        "mark_sec": row["mark_sec"],
        "duration_sec": row["duration_sec"],
        "file_name": row["file_name"],
        "video_url": row["file_path"],
        "created_at": row["created_at"],
        "result": json.loads(row["result_json"]),
    }
