import os as _os
from dotenv import load_dotenv
_env_path = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '.env')
load_dotenv(dotenv_path=_env_path, override=True)

from flask import Flask, render_template, request, session, redirect, send_file
import pymysql
import pandas as pd
import numpy as np
import io
import json
import os
import uuid
import time
import glob
import re
import logging
import threading
import random
from queue import Queue, Empty
from contextlib import contextmanager
from werkzeug.security import generate_password_hash, check_password_hash

# ---- 日志配置 ----
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger(__name__)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "exam_secret_key_change_me")
app.permanent_session_lifetime = 3600  # session 1小时过期

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
ALLOWED_EXTENSIONS = {"csv", "xls", "xlsx", "json", "txt", "tsv"}
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "temp_data")


# ============================================================
# 安全 HTTP 响应头
# ============================================================
@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


# ============================================================
# 数据库连接池（基于 queue.Queue，无需额外依赖）
# ============================================================
_db_pool = Queue(maxsize=5)
_pool_lock = threading.Lock()

def _create_conn():
    return pymysql.connect(
        host=os.environ.get("DB_HOST", "127.0.0.1"),
        port=int(os.environ.get("DB_PORT", "3306")),
        user=os.environ.get("DB_USER", "root"),
        password=os.environ.get("DB_PASSWORD", "adny"),
        database=os.environ.get("DB_NAME", "datamining_exam"),
        charset="utf8mb4",
    )

def _acquire_conn():
    """从连接池获取连接；池空则新建"""
    try:
        conn = _db_pool.get_nowait()
        try:
            conn.ping(reconnect=True)
            return conn
        except Exception:
            return _create_conn()
    except Empty:
        return _create_conn()

def _release_conn(conn):
    """将连接归还连接池"""
    try:
        _db_pool.put_nowait(conn)
    except Exception:
        try:
            conn.close()
        except Exception:
            pass


# ============================================================
# 速率限制
# ============================================================
_rate_store = {}
_rate_lock = threading.Lock()

def _check_rate(key, max_req=10, window=60):
    """简单的 IP+操作 速率限制；返回 True 表示未超限"""
    ip = request.remote_addr or "127.0.0.1"
    full_key = f"{ip}:{key}"
    now = time.time()
    with _rate_lock:
        if full_key not in _rate_store:
            _rate_store[full_key] = []
        _rate_store[full_key] = [t for t in _rate_store[full_key] if now - t < window]
        if len(_rate_store[full_key]) >= max_req:
            return False
        _rate_store[full_key].append(now)
        return True


# ============================================================
# CSRF 保护
# ============================================================
def _get_csrf_token():
    """获取当前 session 的 CSRF token，不存在则生成"""
    token = session.get("_csrf_token")
    if not token:
        token = uuid.uuid4().hex
        session["_csrf_token"] = token
    return token

def _validate_csrf():
    """验证 CSRF token：表单字段 _csrf_token 或请求头 X-CSRF-Token"""
    token = request.headers.get("X-CSRF-Token") or request.form.get("_csrf_token")
    stored = session.get("_csrf_token")
    return stored is not None and token is not None and token == stored

@app.before_request
def csrf_and_cleanup():
    """对所有状态变更请求进行 CSRF 验证；周期性触发临时文件清理"""
    # 周期性触发临时文件清理（~10% 概率，避免每次请求都扫描目录）
    if random.random() < 0.1:
        _cleanup_old_files()

    if request.method in ("GET", "HEAD", "OPTIONS"):
        return None

    # 登录/注册的 POST 通过表单隐藏字段验证 CSRF（不走 X-CSRF-Token）
    if request.path in ("/login", "/register"):
        if not _validate_csrf():
            return render_template(
                "login.html" if "/login" in request.path else "register.html",
                message="CSRF 验证失败，请刷新页面后重试",
                csrf_token=_get_csrf_token(),
            )
        return None

    # API 端点通过 X-CSRF-Token 请求头验证
    if request.path.startswith("/api/"):
        if not _validate_csrf():
            return {"ok": False, "error": "CSRF 验证失败，请刷新页面后重试"}, 403

    return None

# ============================================================
# 分析历史记录（加分项：多数据表 + 数据关联）
# ============================================================
def _log_analysis(action, filename="", row_count=0, col_count=0, file_size=0, details=None):
    """将分析操作记录到 analysis_history 表"""
    if "username" not in session:
        return
    try:
        with get_cursor() as (db, cursor):
            # 获取 user_id
            cursor.execute("SELECT id FROM users WHERE username=%s", (session["username"],))
            row = cursor.fetchone()
            if not row:
                return
            user_id = row[0]
            sql = """INSERT INTO analysis_history
                     (user_id, filename, file_size, row_count, col_count, action, details)
                     VALUES (%s,%s,%s,%s,%s,%s,%s)"""
            cursor.execute(sql, (
                user_id, filename, file_size or 0,
                row_count or 0, col_count or 0,
                action, json.dumps(details, ensure_ascii=False) if details else None
            ))
    except Exception:
        log.exception("分析历史记录写入失败")  # 记录失败不影响主流程


# 所有模板自动注入 CSRF token
@app.context_processor
def inject_csrf_token():
    return {"csrf_token": _get_csrf_token()}


# ============================================================
# 临时文件管理
# ============================================================
def _ensure_data_dir():
    os.makedirs(DATA_DIR, exist_ok=True)

def _cleanup_old_files():
    """删除超过 1 小时的旧临时数据文件"""
    now = time.time()
    for f in glob.glob(os.path.join(DATA_DIR, "*.json")):
        if now - os.path.getmtime(f) > 3600:
            try:
                os.remove(f)
            except OSError:
                pass

def save_session_data(data_dict):
    """将数据集保存到服务端临时文件，session 只存 key + 元数据"""
    _ensure_data_dir()
    key = session.get("data_key")
    if not key:
        key = uuid.uuid4().hex
        session["data_key"] = key
    filepath = os.path.join(DATA_DIR, f"{key}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data_dict, f, ensure_ascii=False)
    _cleanup_old_files()
    return key

def load_session_data():
    """从服务端临时文件加载完整数据集"""
    key = session.get("data_key")
    if not key:
        return None
    filepath = os.path.join(DATA_DIR, f"{key}.json")
    if not os.path.exists(filepath):
        return None
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


# ============================================================
# 文件解析器 & 工具函数
# ============================================================
PARSERS = {
    "csv":  lambda f: pd.read_csv(f),
    "xls":  lambda f: pd.read_excel(f),
    "xlsx": lambda f: pd.read_excel(f),
    "json": lambda f: pd.read_json(f),
    "txt":  lambda f: pd.read_csv(f, sep="\t"),
    "tsv":  lambda f: pd.read_csv(f, sep="\t"),
}

@contextmanager
def get_cursor():
    """数据库游标上下文管理器 —— 自动 commit / rollback / 归还连接池"""
    db = _acquire_conn()
    cursor = db.cursor()
    try:
        yield db, cursor
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        cursor.close()
        _release_conn(db)

def sanitize_dataframe(df):
    """将 datetime 列转为字符串，并将 NaN 替换为 None（JSON 可序列化）"""
    for col in df.columns:
        if df[col].dtype == "datetime64[ns]":
            df[col] = df[col].astype(str)
        elif df[col].dtype == "object":
            df[col] = df[col].where(df[col].notna(), None)
    df = df.where(df.notna(), None)
    return df

def _safe_filename(name):
    """从文件名中提取安全的 base name，去除路径穿越字符"""
    base = name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1] if "/" in name or "\\" in name else name
    base = base.rsplit(".", 1)[0] if "." in base else base
    base = re.sub(r'[^\w一-鿿-]', '_', base)
    return base.strip("_") or "data"


def parse_file(file_stream, filename):
    """根据文件扩展名用 pandas 解析文件，返回 (ok, data_or_error)"""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if ext not in ALLOWED_EXTENSIONS:
        return False, "不支持的文件格式，支持: csv, xls, xlsx, json, txt, tsv"

    parser = PARSERS.get(ext)
    if not parser:
        return False, "不支持的文件格式"

    try:
        df = parser(file_stream)
    except Exception as e:
        log.exception("文件解析失败: %s", filename)
        return False, f"文件解析失败: {str(e)}"

    # 将 Timestamp 等非 JSON 类型转换为字符串，NaN 替换为 None
    df = sanitize_dataframe(df)

    columns = df.columns.tolist()
    dtypes = [str(dt) for dt in df.dtypes.tolist()]

    all_rows = df.values.tolist()
    total_rows = len(all_rows)
    preview_rows = min(total_rows, 50)

    # 复用 build_stats_and_missing，消除重复代码
    stats, missing, numeric_column_names, categorical_cols = build_stats_and_missing(df)

    return True, {
        "filename": filename,
        "columns": columns,
        "dtypes": dtypes,
        "rows": all_rows[:preview_rows],
        "total_rows": total_rows,
        "stats": stats,
        "preview_rows": preview_rows,
        "missing": missing,
        "numeric_columns": numeric_column_names,
        "categorical_columns": categorical_cols,
        "_all_rows": all_rows,  # 全量数据，避免调用方重复解析
    }

def get_df_from_session():
    """从服务端临时文件重建 DataFrame，若没有数据则返回 None"""
    data = load_session_data()
    if not data:
        return None
    return pd.DataFrame(data["all_rows"], columns=data["columns"])


def build_stats_and_missing(df):
    """构建增强统计信息和缺失值信息，返回 (stats, missing, numeric_cols, categorical_cols)"""
    total_rows = len(df)

    # 缺失值统计（所有列）
    missing = {}
    for col in df.columns:
        null_count = int(df[col].isna().sum())
        missing[str(col)] = {
            "nulls": null_count,
            "rate": round(null_count / total_rows * 100, 2) if total_rows > 0 else 0,
        }

    # 数值列增强统计
    numeric_cols = df.select_dtypes(include=["int64", "float64"]).columns
    stats = {}
    for col in numeric_cols:
        col_data = df[col].dropna()
        if len(col_data) > 0:
            stats[str(col)] = {
                "min": round(float(col_data.min()), 2),
                "max": round(float(col_data.max()), 2),
                "mean": round(float(col_data.mean()), 2),
                "median": round(float(col_data.median()), 2),
                "std": round(float(col_data.std()), 2),
                "q1": round(float(col_data.quantile(0.25)), 2),
                "q3": round(float(col_data.quantile(0.75)), 2),
                "nulls": int(df[col].isna().sum()),
            }

    numeric_column_names = [str(c) for c in numeric_cols]
    categorical_cols = []
    for col in df.columns:
        if df[col].dtype == "object":
            categorical_cols.append(str(col))
        elif df[col].dtype in ("int64", "float64") and df[col].nunique() <= 15:
            categorical_cols.append(str(col))

    return stats, missing, numeric_column_names, categorical_cols


# ============================================================
# 路由：页面
# ============================================================
@app.route("/")
def index():
    if "username" in session:
        return render_template("index.html", username=session["username"])
    return render_template("landing.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        # 速率限制：每分钟最多 5 次注册
        if not _check_rate("register", max_req=5, window=60):
            return render_template("register.html", message="请求过于频繁，请稍后再试")

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        confirm_password = request.form.get("confirm_password", "").strip()
        # 服务器端验证：检查空值
        if not username or not password:
            return render_template("register.html", message="用户名和密码不能为空")
        if len(password) < 6:
            return render_template("register.html", message="密码长度至少 6 位")
        if password != confirm_password:
            return render_template("register.html", message="两次输入的密码不一致")
        try:
            with get_cursor() as (db, cursor):
                hashed = generate_password_hash(password)
                sql = "insert into users(username,password) values(%s,%s)"
                cursor.execute(sql, (username, hashed))
            return render_template("register.html", message="注册成功")
        except pymysql.err.IntegrityError:
            return render_template("register.html", message="用户名已存在")
        except pymysql.err.OperationalError:
            return render_template("register.html", message="数据库连接失败，请检查MySQL是否启动")
        except pymysql.err.ProgrammingError:
            return render_template("register.html", message="数据表不存在，请先执行init.sql初始化数据库")
        except Exception:
            log.exception("注册失败: %s", username)
            return render_template("register.html", message="注册失败，请稍后再试")
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        # 速率限制：每分钟最多 10 次登录
        if not _check_rate("login", max_req=10, window=60):
            return render_template("login.html", message="请求过于频繁，请稍后再试")

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        if not username or not password:
            return render_template("login.html", message="用户名和密码不能为空")
        try:
            with get_cursor() as (db, cursor):
                sql = "select password from users where username=%s"
                cursor.execute(sql, (username,))
                row = cursor.fetchone()
                if row is None:
                    return render_template("login.html", message="用户名不存在")
                if not check_password_hash(row[0], password):
                    return render_template("login.html", message="密码错误")
            session["username"] = username
            session.permanent = True  # 使 permanent_session_lifetime 生效
            return redirect("/")
        except pymysql.err.OperationalError:
            return render_template("login.html", message="数据库连接失败，请检查MySQL是否启动")
        except pymysql.err.ProgrammingError:
            return render_template("login.html", message="数据表不存在，请先执行init.sql初始化数据库")
        except Exception:
            log.exception("登录失败: %s", username)
            return render_template("login.html", message="登录失败，请稍后再试")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.pop("username", None)
    session.pop("_csrf_token", None)
    return redirect("/")


# ============================================================
# API：上传
# ============================================================
@app.route("/api/upload", methods=["POST"])
def api_upload():
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    file = request.files.get("file")
    if not file or file.filename == "":
        return {"ok": False, "error": "未选择文件"}, 400

    # 检查文件大小
    file.seek(0, 2)
    size = file.tell()
    file.seek(0)
    if size > MAX_FILE_SIZE:
        return {"ok": False, "error": f"文件过大，上限 10MB，当前文件 {size / 1024 / 1024:.1f}MB"}, 400

    # 一次读取，一次解析（不再重复解析）
    file_bytes = file.read()

    ok, result = parse_file(io.BytesIO(file_bytes), file.filename)
    if not ok:
        return {"ok": False, "error": result}, 400

    # 使用 parse_file 已返回的全量数据存入 session，消除重复解析
    try:
        save_session_data({
            "columns": result["columns"],
            "dtypes": result["dtypes"],
            "all_rows": result["_all_rows"],
            "total_rows": result["total_rows"],
            "filename": result["filename"],
            "missing": result["missing"],
            "numeric_columns": result["numeric_columns"],
            "categorical_columns": result["categorical_columns"],
        })
    except Exception as e:
        log.exception("文件写入缓存失败: %s", file.filename)
        return {"ok": False, "error": f"文件写入缓存失败: {str(e)}"}, 500

    # 移除内部字段后返回
    result.pop("_all_rows", None)
    result["ok"] = True

    # 记录分析历史
    _log_analysis("upload", filename=result["filename"],
                  row_count=result["total_rows"], col_count=len(result["columns"]),
                  file_size=size)

    return result


# ============================================================
# API：数据清洗
# ============================================================
@app.route("/api/clean", methods=["POST"])
def api_clean():
    """数据清洗：删除空值行 或 删除重复行（通过 action 参数区分）"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    data = load_session_data()
    if not data:
        return {"ok": False, "error": "无数据可清洗"}, 400

    # 获取操作类型：drop_null（删除空值）或 drop_dup（删除重复）
    action = ""
    if request.is_json:
        action = request.json.get("action", "")

    if action not in ("drop_null", "drop_dup"):
        return {"ok": False, "error": "请指定操作类型: drop_null 或 drop_dup"}, 400

    df = pd.DataFrame(data["all_rows"], columns=data["columns"])
    original_count = len(df)

    null_removed = 0
    dup_removed = 0

    if action == "drop_null":
        # 删除含有空值的行
        df = df.dropna()
        null_removed = original_count - len(df)
    elif action == "drop_dup":
        # 删除重复行
        df_before = len(df)
        df = df.drop_duplicates()
        dup_removed = df_before - len(df)

    # 处理数据类型（datetime转str，NaN转None）
    df = sanitize_dataframe(df)

    # 重新计算数值列统计
    stats, missing, numeric_columns, categorical_columns = build_stats_and_missing(df)

    # 更新服务端数据文件
    save_session_data({
        "columns": df.columns.tolist(),
        "dtypes": [str(dt) for dt in df.dtypes.tolist()],
        "all_rows": df.values.tolist(),
        "total_rows": len(df),
        "filename": data["filename"],
        "missing": missing,
        "numeric_columns": numeric_columns,
        "categorical_columns": categorical_columns,
    })

    preview_rows = min(len(df), 50)
    result = {
        "ok": True,
        "action": action,
        "original_count": original_count,
        "null_removed": null_removed,
        "dup_removed": dup_removed,
        "final_count": len(df),
        "columns": df.columns.tolist(),
        "dtypes": [str(dt) for dt in df.dtypes.tolist()],
        "rows": df.values.tolist()[:preview_rows],
        "total_rows": len(df),
        "stats": stats,
        "missing": missing,
        "numeric_columns": numeric_columns,
        "categorical_columns": categorical_columns,
        "preview_rows": preview_rows,
        "filename": data["filename"],
    }

    # 记录分析历史
    _log_analysis(action, filename=data["filename"],
                  row_count=result["final_count"], col_count=len(result["columns"]),
                  details={"removed": null_removed or dup_removed, "original": original_count})

    return result


# ========== 需求1：缺失值统计 API ==========
@app.route("/api/missing")
def api_missing():
    """返回每个字段的缺失值数量和缺失率"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    data = load_session_data()
    if not data:
        return {"ok": False, "error": "无数据"}, 400

    df = get_df_from_session()
    if df is None:
        return {"ok": False, "error": "数据加载失败"}, 500

    total_rows = len(df)
    missing_list = []
    for col in df.columns:
        null_count = int(df[col].isna().sum())
        missing_list.append({
            "column": str(col),
            "dtype": str(df[col].dtype),
            "nulls": null_count,
            "non_nulls": total_rows - null_count,
            "rate": round(null_count / total_rows * 100, 2) if total_rows > 0 else 0,
        })

    return {
        "ok": True,
        "total_rows": total_rows,
        "missing": missing_list,
        "columns_with_nulls": [m for m in missing_list if m["nulls"] > 0],
        "total_null_cells": sum(m["nulls"] for m in missing_list),
    }


# ========== 需求3：分类字段统计 API ==========
@app.route("/api/categorical/<col>")
def api_categorical(col):
    """对某个分类字段进行数量统计（value_counts）"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    df = get_df_from_session()
    if df is None:
        return {"ok": False, "error": "无数据"}, 400

    if col not in df.columns:
        return {"ok": False, "error": f"列 '{col}' 不存在"}, 400

    # 值计数（包括缺失值统计）
    value_counts = df[col].value_counts(dropna=False).head(30)
    total = len(df)

    counts_list = []
    for val, cnt in value_counts.items():
        # 将 NaN 显示为 "(空值)"
        try:
            label = "(空值)" if (isinstance(val, float) and np.isnan(val)) or val is None else str(val)
        except Exception:
            label = str(val)
        counts_list.append({
            "value": label,
            "count": int(cnt),
            "rate": round(int(cnt) / total * 100, 2),
        })

    return {
        "ok": True,
        "column": str(col),
        "dtype": str(df[col].dtype),
        "unique_count": int(df[col].nunique()),
        "total_rows": total,
        "counts": counts_list,
    }


# ========== 需求4：字段筛选与排序 API ==========
@app.route("/api/filter", methods=["POST"])
def api_filter():
    """根据某个字段进行筛选或排序，支持分页"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    df = get_df_from_session()
    if df is None:
        return {"ok": False, "error": "无数据"}, 400
    original_total = len(df)

    body = request.json or {}
    conditions = body.get("conditions", [])
    sort_by = body.get("sort_by", "")
    sort_order = body.get("sort_order", "asc")

    # 应用筛选条件
    for cond in conditions:
        col = cond.get("column", "")
        op = cond.get("op", "==")
        val = cond.get("value", "")

        if col not in df.columns:
            continue

        try:
            if op in (">", "<", ">=", "<="):
                # 数值比较
                num_val = float(val)
                if op == ">":
                    df = df[pd.to_numeric(df[col], errors="coerce") > num_val]
                elif op == "<":
                    df = df[pd.to_numeric(df[col], errors="coerce") < num_val]
                elif op == ">=":
                    df = df[pd.to_numeric(df[col], errors="coerce") >= num_val]
                elif op == "<=":
                    df = df[pd.to_numeric(df[col], errors="coerce") <= num_val]
            elif op == "==":
                df = df[df[col].astype(str) == str(val)]
            elif op == "!=":
                df = df[df[col].astype(str) != str(val)]
            elif op == "contains":
                df = df[df[col].astype(str).str.contains(str(val), case=False, na=False)]
        except (ValueError, TypeError):
            continue

    # 排序
    if sort_by and sort_by in df.columns:
        df = df.sort_values(by=sort_by, ascending=(sort_order == "asc"))
        df = df.reset_index(drop=True)

    # 处理数据类型
    df = sanitize_dataframe(df)

    # 分页
    try:
        page = int(body.get("page", 1))
        per_page = int(body.get("per_page", 50))
    except (ValueError, TypeError):
        page = 1
        per_page = 50
    per_page = min(max(per_page, 10), 200)

    total = len(df)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))

    start = (page - 1) * per_page
    page_df = df.iloc[start:start + per_page]

    stats, missing, numeric_columns, categorical_columns = build_stats_and_missing(df)

    result = {
        "ok": True,
        "filtered_count": len(df),
        "original_count": original_total,
        "columns": df.columns.tolist(),
        "dtypes": [str(dt) for dt in df.dtypes.tolist()],
        "rows": page_df.values.tolist(),
        "total_rows": len(df),
        "stats": stats,
        "missing": missing,
        "preview_rows": len(page_df),
        "page": page,
        "total_pages": total_pages,
        "per_page": per_page,
    }

    # 记录分析历史
    data = load_session_data()
    fname = data.get("filename", "") if data else ""
    _log_analysis("filter", filename=fname,
                  row_count=result["filtered_count"], col_count=len(result["columns"]),
                  details={"conditions": conditions, "sort_by": sort_by})

    return result


# ========== 需求5：图表分类统计数据 API ==========
@app.route("/api/chart-data", methods=["POST"])
def api_chart_data():
    """返回用于图表展示的数据（用户可选择X轴列和Y轴列）"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    df = get_df_from_session()
    if df is None:
        return {"ok": False, "error": "无数据"}, 400

    body = request.json or {}
    x_col = body.get("x_col", "")
    y_col = body.get("y_col", "")
    chart_type = body.get("chart_type", "bar")

    # 如果未指定列，自动选择
    if not x_col or x_col not in df.columns:
        # 选第一个非数值列
        for c in df.columns:
            if df[c].dtype == "object":
                x_col = c
                break
        if not x_col:
            x_col = df.columns[0]

    # 散点图需要两个数值列
    if chart_type == "scatter":
        if not y_col or y_col not in df.columns:
            return {"ok": False, "error": "散点图需要同时选择 X 轴和 Y 轴（均为数值列）"}, 400
        if df[y_col].dtype not in ("int64", "float64"):
            return {"ok": False, "error": f"Y轴列 '{y_col}' 必须是数值类型"}, 400

    # 直方图只需要X轴
    if chart_type == "histogram":
        use_value_counts = False  # 直方图不使用value_counts逻辑
    else:
        use_value_counts = False
        if not y_col or y_col not in df.columns:
            # 如果没指定Y列，对X列做 value_counts（分类统计）
            use_value_counts = True
        else:
            # 如果指定了Y列，检查是否为数值
            if df[y_col].dtype not in ("int64", "float64"):
                use_value_counts = True

    if use_value_counts:
        # 需求5：分类统计图表数据
        vc = df[x_col].value_counts(dropna=False).head(20)
        labels = []
        values = []
        for val, cnt in vc.items():
            try:
                label = "(空值)" if (isinstance(val, float) and np.isnan(val)) or val is None else str(val)
            except Exception:
                label = str(val)
            labels.append(label)
            values.append(int(cnt))
        return {
            "ok": True,
            "chart_type": chart_type,
            "x_col": str(x_col),
            "y_col": "(分类计数)",
            "labels": labels,
            "values": values,
            "is_categorical": True,
        }
    else:
        # 数值图表数据
        if chart_type == "scatter":
            # 散点图：返回原始 (x, y) 数据点（最多500个）
            xy_df = df[[x_col, y_col]].dropna().head(500)
            scatter_points = []
            for _, row in xy_df.iterrows():
                scatter_points.append({
                    "x": round(float(row[x_col]), 2),
                    "y": round(float(row[y_col]), 2),
                })
            return {
                "ok": True,
                "chart_type": "scatter",
                "x_col": str(x_col),
                "y_col": str(y_col),
                "scatter_data": scatter_points,
                "is_categorical": False,
            }
        elif chart_type == "histogram":
            # 直方图：对数值列分箱统计
            numeric_data = pd.to_numeric(df[x_col], errors="coerce").dropna()
            if len(numeric_data) == 0:
                return {"ok": False, "error": f"列 '{x_col}' 没有有效数值数据"}
            counts, bin_edges = np.histogram(numeric_data, bins=min(15, int(len(numeric_data) ** 0.5) + 1))
            labels = [f"{bin_edges[i]:.1f}~{bin_edges[i+1]:.1f}" for i in range(len(bin_edges) - 1)]
            return {
                "ok": True,
                "chart_type": "histogram",
                "x_col": str(x_col),
                "y_col": "频次",
                "labels": labels,
                "values": counts.tolist(),
                "is_categorical": False,
            }
        else:
            # 聚合：按 x_col 分组，对 y_col 求均值
            grouped = df.groupby(x_col)[y_col].mean().sort_values(ascending=False).head(20)
            labels = [str(k) for k in grouped.index]
            values = [round(float(v), 2) for v in grouped.values]
        return {
            "ok": True,
            "chart_type": chart_type,
            "x_col": str(x_col),
            "y_col": str(y_col),
            "labels": labels,
            "values": values,
            "is_categorical": False,
        }


# ========== 需求6：相关性分析 API ==========
@app.route("/api/correlation")
def api_correlation():
    """计算数值列之间的 Pearson 相关系数矩阵"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    df = get_df_from_session()
    if df is None:
        return {"ok": False, "error": "无数据"}, 400

    numeric_df = df.select_dtypes(include=["int64", "float64"])
    if numeric_df.shape[1] < 2:
        return {"ok": False, "error": "至少需要2个数值列才能计算相关性"}, 400

    # 计算相关系数矩阵
    corr_matrix = numeric_df.corr().round(3)

    # 转换为前端可用的格式
    columns = corr_matrix.columns.tolist()
    matrix = []
    for i, row_col in enumerate(columns):
        row_data = {"column": str(row_col), "values": {}}
        for j, col_col in enumerate(columns):
            row_data["values"][str(col_col)] = float(corr_matrix.iloc[i, j])
        matrix.append(row_data)

    return {
        "ok": True,
        "columns": [str(c) for c in columns],
        "matrix": matrix,
    }


# ========== 需求6：异常值检测 API（IQR方法）==========
@app.route("/api/outliers/<col>")
def api_outliers(col):
    """使用 IQR 方法检测指定数值列的异常值"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    df = get_df_from_session()
    if df is None:
        return {"ok": False, "error": "无数据"}, 400

    if col not in df.columns:
        return {"ok": False, "error": f"列 '{col}' 不存在"}, 400

    # 确保是数值列
    numeric_data = pd.to_numeric(df[col], errors="coerce").dropna()
    if len(numeric_data) == 0:
        return {"ok": False, "error": f"列 '{col}' 没有有效的数值数据"}, 400

    Q1 = float(numeric_data.quantile(0.25))
    Q3 = float(numeric_data.quantile(0.75))
    IQR = Q3 - Q1
    lower_bound = round(Q1 - 1.5 * IQR, 2)
    upper_bound = round(Q3 + 1.5 * IQR, 2)

    # 找出异常行索引
    full_col = pd.to_numeric(df[col], errors="coerce")
    outlier_mask = (full_col < lower_bound) | (full_col > upper_bound)
    outlier_indices = df[outlier_mask].index.tolist()

    # 获取异常数据的前20行
    outlier_rows = df.loc[outlier_indices].head(20)
    outlier_rows = sanitize_dataframe(outlier_rows)
    outlier_data = outlier_rows.values.tolist()

    return {
        "ok": True,
        "column": str(col),
        "Q1": round(Q1, 2),
        "Q3": round(Q3, 2),
        "IQR": round(IQR, 2),
        "lower_bound": lower_bound,
        "upper_bound": upper_bound,
        "outlier_count": int(outlier_mask.sum()),
        "total_count": len(df),
        "outlier_rate": round(int(outlier_mask.sum()) / len(df) * 100, 2) if len(df) > 0 else 0,
        "outlier_rows": outlier_data,
        "outlier_indices": outlier_indices[:20],
        "columns": df.columns.tolist(),
    }


# ========== 需求6：K-Means 聚类分析 API ==========
@app.route("/api/cluster", methods=["POST"])
def api_cluster():
    """使用 K-Means 算法对数值列进行聚类分析"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    df = get_df_from_session()
    if df is None:
        return {"ok": False, "error": "无数据"}, 400

    try:
        from sklearn.cluster import KMeans
        from sklearn.preprocessing import StandardScaler
    except ImportError:
        return {"ok": False, "error": "请安装 scikit-learn: pip install scikit-learn"}, 500

    body = request.json or {}
    k = min(max(int(body.get("k", 3)), 2), 10)  # 限制 k 在 2-10
    selected_cols = body.get("columns", [])

    # 如果未指定列，使用所有数值列
    if not selected_cols:
        selected_cols = [str(c) for c in df.select_dtypes(include=["int64", "float64"]).columns]

    # 验证列存在且为数值类型
    valid_cols = []
    for c in selected_cols:
        if c in df.columns:
            valid_cols.append(c)
    if len(valid_cols) < 2:
        return {"ok": False, "error": "至少需要2个有效的数值列进行聚类"}, 400

    # 准备数据：删除含空值的行
    cluster_df = df[valid_cols].dropna()
    if len(cluster_df) < k:
        return {"ok": False, "error": f"有效数据行数({len(cluster_df)})少于聚类数({k})"}, 400

    # 标准化
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(cluster_df)

    # K-Means 聚类
    kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
    labels = kmeans.fit_predict(X_scaled)

    # 聚类大小
    cluster_sizes = {}
    for i in range(k):
        cluster_sizes[int(i)] = int((labels == i).sum())

    # 聚类中心（逆标准化）
    centroids_scaled = kmeans.cluster_centers_
    centroids_original = scaler.inverse_transform(centroids_scaled)
    centroids = []
    for i in range(k):
        centroid = {}
        for j, col_name in enumerate(valid_cols):
            centroid[str(col_name)] = round(float(centroids_original[i, j]), 2)
        centroid["cluster"] = i
        centroid["size"] = cluster_sizes[i]
        centroids.append(centroid)

    # 返回部分聚类结果（前50行带标签）
    result_df = cluster_df.copy()
    result_df["_cluster"] = labels
    result_df = sanitize_dataframe(result_df)
    preview = result_df.head(50)

    cluster_result = {
        "ok": True,
        "k": k,
        "columns": valid_cols,
        "cluster_sizes": [{"cluster": i, "size": cluster_sizes[i]} for i in range(k)],
        "centroids": centroids,
        "preview_rows": preview.values.tolist(),
        "preview_columns": preview.columns.tolist(),
        "total_rows": len(result_df),
        "inertia": round(float(kmeans.inertia_), 2),
    }

    # 记录分析历史
    data = load_session_data()
    fname = data.get("filename", "") if data else ""
    _log_analysis("cluster", filename=fname,
                  row_count=len(result_df), col_count=len(valid_cols),
                  details={"k": k, "inertia": cluster_result["inertia"]})

    return cluster_result


# ========== 优化：分页数据 API ==========
@app.route("/api/data-page")
def api_data_page():
    """分页返回表格数据，支持大数据集"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    df = get_df_from_session()
    if df is None:
        return {"ok": False, "error": "无数据"}, 400

    try:
        page = int(request.args.get("page", 1))
        per_page = int(request.args.get("per_page", 50))
    except ValueError:
        return {"ok": False, "error": "页码参数无效"}, 400

    per_page = min(max(per_page, 10), 200)  # 限制 10-200 行/页
    total = len(df)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))

    start = (page - 1) * per_page
    end = min(start + per_page, total)

    page_df = df.iloc[start:end]
    page_df = sanitize_dataframe(page_df)

    return {
        "ok": True,
        "page": page,
        "per_page": per_page,
        "total_rows": total,
        "total_pages": total_pages,
        "columns": df.columns.tolist(),
        "dtypes": [str(dt) for dt in df.dtypes.tolist()],
        "rows": page_df.values.tolist(),
    }


# ========== 全局搜索 API ==========
@app.route("/api/search")
def api_search():
    """跨所有行搜索关键字，返回匹配行（分页）"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    df = get_df_from_session()
    if df is None:
        return {"ok": False, "error": "无数据"}, 400

    q = request.args.get("q", "").strip()
    if not q:
        return {"ok": False, "error": "请输入搜索关键字"}, 400

    try:
        page = int(request.args.get("page", 1))
        per_page = int(request.args.get("per_page", 50))
    except ValueError:
        return {"ok": False, "error": "页码参数无效"}, 400
    per_page = min(max(per_page, 10), 200)

    # 在所有列中搜索匹配行
    mask = pd.Series(False, index=df.index)
    for col in df.columns:
        mask |= df[col].astype(str).str.contains(q, case=False, na=False)
    result_df = df[mask]

    total = len(result_df)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))
    start = (page - 1) * per_page
    page_df = result_df.iloc[start:start + per_page].copy()
    page_df = sanitize_dataframe(page_df)  # 修复：NaN → None 确保 JSON 可序列化

    return {
        "ok": True,
        "query": q,
        "page": page,
        "per_page": per_page,
        "total_rows": total,
        "total_pages": total_pages,
        "columns": df.columns.tolist(),
        "dtypes": [str(dt) for dt in df.dtypes.tolist()],
        "rows": page_df.values.tolist(),
    }


# ========== 优化：列值建议 API（用于筛选自动补全）==========
@app.route("/api/column-values/<col>")
def api_column_values(col):
    """返回某列的前20个唯一值（用于筛选建议）"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    df = get_df_from_session()
    if df is None:
        return {"ok": False, "error": "无数据"}, 400

    if col not in df.columns:
        return {"ok": False, "error": f"列 '{col}' 不存在"}, 400

    # 取前20个出现最多的值
    top_values = df[col].value_counts().head(20).index.tolist()
    values = []
    for v in top_values:
        try:
            if isinstance(v, float) and np.isnan(v):
                values.append("")
            else:
                values.append(str(v))
        except Exception:
            values.append(str(v))

    return {
        "ok": True,
        "column": str(col),
        "values": [v for v in values if v],  # 过滤空字符串
    }


# ========== 加分项：分析历史记录 API ==========
@app.route("/api/history")
def api_history():
    """返回当前用户的分析操作历史"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    try:
        with get_cursor() as (db, cursor):
            cursor.execute("""SELECT filename, file_size, row_count, col_count, action,
                                     details, h.created_at
                              FROM analysis_history h
                              JOIN users u ON h.user_id = u.id
                              WHERE u.username = %s
                              ORDER BY h.created_at DESC LIMIT 50""",
                           (session["username"],))
            rows = cursor.fetchall()
            history = []
            for r in rows:
                history.append({
                    "filename": r[0], "file_size": r[1],
                    "row_count": r[2], "col_count": r[3],
                    "action": r[4], "details": r[5],
                    "created_at": str(r[6]),
                })
            return {"ok": True, "history": history}
    except Exception as e:
        log.exception("获取分析历史失败")
        return {"ok": True, "history": [], "error": str(e)}


# ========== 加分项：AI 智能分析 API（第三方大模型接口）==========
@app.route("/api/ai-insight", methods=["POST"])
def api_ai_insight():
    """调用大模型 API 对数据进行智能分析（OpenAI 兼容接口）"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    api_key = os.environ.get("AI_API_KEY", "")
    api_base = os.environ.get("AI_API_BASE", "https://api.deepseek.com")
    model = os.environ.get("AI_MODEL", "deepseek-chat")

    if not api_key:
        return {"ok": False, "error": "未配置 AI_API_KEY 环境变量，请设置大模型 API 密钥"}, 400

    body = request.json or {}
    question = body.get("question", "请对数据做简要分析")

    # 获取当前数据集摘要
    data = load_session_data()
    if not data:
        return {"ok": False, "error": "请先上传数据"}, 400

    df = pd.DataFrame(data["all_rows"], columns=data["columns"])
    total_rows = len(df)
    total_cols = len(df.columns)

    # 构建数据摘要作为 prompt 上下文
    summary_lines = []
    summary_lines.append(f"文件名: {data.get('filename', 'unknown')}")
    summary_lines.append(f"数据规模: {total_rows} 行 × {total_cols} 列")
    summary_lines.append(f"列名: {', '.join(str(c) for c in df.columns[:30])}")

    # 数值列统计摘要
    num_cols = df.select_dtypes(include=["int64", "float64"]).columns[:10]
    for c in num_cols:
        col_data = df[c].dropna()
        if len(col_data) > 0:
            summary_lines.append(
                f"{c}: min={col_data.min():.2f}, max={col_data.max():.2f}, "
                f"mean={col_data.mean():.2f}, median={col_data.median():.2f}"
            )

    # 缺失值摘要
    null_counts = {str(c): int(df[c].isna().sum()) for c in df.columns}
    cols_with_null = {c: n for c, n in null_counts.items() if n > 0}
    if cols_with_null:
        summary_lines.append(f"含缺失值的列: {cols_with_null}")

    data_summary = "\n".join(summary_lines)

    system_prompt = (
        "你是一个数据分析专家。根据用户提供的数据摘要信息，给出专业的分析见解。"
        "回答应简洁、结构化，包含：1) 数据概览 2) 关键发现 3) 分析建议。"
        "使用中文回答，控制在300字以内。"
    )
    user_prompt = f"数据摘要:\n{data_summary}\n\n用户问题: {question}"

    try:
        import urllib.request
        req_body = json.dumps({
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": 600,
            "temperature": 0.7,
        }).encode("utf-8")

        req = urllib.request.Request(
            f"{api_base.rstrip('/')}/v1/chat/completions",
            data=req_body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            ai_response = json.loads(resp.read().decode("utf-8"))
            insight = ai_response["choices"][0]["message"]["content"]
            return {"ok": True, "insight": insight, "model": model}
    except Exception as e:
        log.exception("AI分析失败")
        return {"ok": False, "error": f"AI分析请求失败: {str(e)}"}, 500


@app.route("/api/export")
def api_export():
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    data = load_session_data()
    if not data:
        return {"ok": False, "error": "无数据可导出"}, 400

    fmt = request.args.get("format", "csv").lower()
    df = pd.DataFrame(data["all_rows"], columns=data["columns"])

    filename = data.get("filename", "data")
    safe_name = _safe_filename(filename)  # 修复：防止路径穿越

    # 记录分析历史
    _log_analysis("export", filename=filename,
                  row_count=len(df), col_count=len(df.columns),
                  details={"format": fmt})

    if fmt == "xlsx":
        buf = io.BytesIO()
        df.to_excel(buf, index=False, engine="openpyxl")
        buf.seek(0)
        return send_file(
            buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=f"{safe_name}.xlsx",
        )
    else:
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        buf.seek(0)
        return send_file(
            io.BytesIO(buf.getvalue().encode("utf-8")),
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"{safe_name}.csv",
        )


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "0") == "1")
