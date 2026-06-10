from flask import Flask, render_template, request, session, redirect, send_file
import pymysql
import pandas as pd
import io
import json
app = Flask(__name__)
app.secret_key = "exam_secret_key_2024"
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
ALLOWED_EXTENSIONS = {"csv", "xls", "xlsx", "json", "txt", "tsv"}
def get_db():
    return pymysql.connect(
        host="127.0.0.1",
        port=3306,
        user="root",
        password="adny",
        database="exam",
        charset="utf8mb4"
    )

def sanitize_dataframe(df):
    """将 datetime 列转为字符串，并将 NaN 替换为 None（JSON 可序列化）"""
    for col in df.columns:
        if df[col].dtype == "datetime64[ns]":
            df[col] = df[col].astype(str)
        elif df[col].dtype == "object":
            df[col] = df[col].where(df[col].notna(), None)
    df = df.where(df.notna(), None)
    return df


def parse_file(file_stream, filename):
    """根据文件扩展名用 pandas 解析文件，返回 (ok, data_or_error)"""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if ext not in ALLOWED_EXTENSIONS:
        return False, "不支持的文件格式，支持: csv, xls, xlsx, json, txt, tsv"

    try:
        if ext == "csv":
            df = pd.read_csv(file_stream)
        elif ext in ("xls", "xlsx"):
            df = pd.read_excel(file_stream)
        elif ext == "json":
            df = pd.read_json(file_stream)
        elif ext in ("txt", "tsv"):
            df = pd.read_csv(file_stream, sep="\t")
        else:
            return False, "不支持的文件格式"
    except Exception as e:
        return False, f"文件解析失败: {str(e)}"

    # 将 Timestamp 等非 JSON 类型转换为字符串，NaN 替换为 None
    df = sanitize_dataframe(df)

    columns = df.columns.tolist()
    dtypes = [str(dt) for dt in df.dtypes.tolist()]

    all_rows = df.values.tolist()
    total_rows = len(all_rows)
    # 预览行数：大于20行、小于50行
    preview_rows = min(total_rows, 50)

    # 计算数值列统计
    numeric_cols = df.select_dtypes(include=["int64", "float64"]).columns
    stats = {}
    for col in numeric_cols:
        col_data = df[col].dropna()
        if len(col_data) > 0:
            stats[str(col)] = {
                "min": round(float(col_data.min()), 2),
                "max": round(float(col_data.max()), 2),
                "mean": round(float(col_data.mean()), 2),
                "nulls": int(df[col].isna().sum()),
            }

    return True, {
        "filename": filename,
        "columns": columns,
        "dtypes": dtypes,
        "rows": all_rows[:preview_rows],
        "total_rows": total_rows,
        "stats": stats,
        "preview_rows": preview_rows,
    }

@app.route("/")
def index():
    if "username" in session:
        return render_template("index.html", username=session["username"])
    return """
    <h1>首页</h1>
    <a href="/login">登录</a> | <a href="/register">注册</a>
    """
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        confirm_password = request.form.get("confirm_password", "").strip()
        # 服务器端验证：检查空值
        if not username or not password:
            return render_template("register.html", message="用户名和密码不能为空")
        if password != confirm_password:
            return render_template("register.html", message="两次输入的密码不一致")
        db = None
        cursor = None
        try:
            db = get_db()
            cursor = db.cursor()
            sql = "insert into users(username,password) values(%s,%s)"
            cursor.execute(sql, (username, password))
            db.commit()
            return render_template("register.html", message="注册成功")
        except pymysql.err.IntegrityError:
            if db:
                db.rollback()
            return render_template("register.html", message="用户名已存在")
        except pymysql.err.OperationalError:
            return render_template("register.html", message="数据库连接失败，请检查MySQL是否启动")
        except pymysql.err.ProgrammingError:
            return render_template("register.html", message="数据表不存在，请先执行init.sql初始化数据库")
        except Exception:
            if db:
                db.rollback()
            return render_template("register.html", message="注册失败，请稍后再试")
        finally:
            if cursor:
                cursor.close()
            if db:
                db.close()
    return render_template("register.html")
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        if not username or not password:
            return render_template("login.html", message="用户名和密码不能为空")
        db = None
        cursor = None
        try:
            db = get_db()
            cursor = db.cursor()
            sql = "select password from users where username=%s"
            cursor.execute(sql, (username,))
            row = cursor.fetchone()
            if row is None:
                return render_template("login.html", message="用户名不存在")
            if row[0] != password:
                return render_template("login.html", message="密码错误")
            session["username"] = username
            return redirect("/")
        except pymysql.err.OperationalError:
            return render_template("login.html", message="数据库连接失败，请检查MySQL是否启动")
        except pymysql.err.ProgrammingError:
            return render_template("login.html", message="数据表不存在，请先执行init.sql初始化数据库")
        except Exception:
            return render_template("login.html", message="登录失败，请稍后再试")
        finally:
            if cursor:
                cursor.close()
            if db:
                db.close()
    return render_template("login.html")

@app.route("/api/upload", methods=["POST"])
def api_upload():
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    file = request.files.get("file")
    if not file or file.filename == "":
        return {"ok": False, "error": "未选择文件"}

    # 检查文件大小
    file.seek(0, 2)
    size = file.tell()
    file.seek(0)
    if size > MAX_FILE_SIZE:
        return {"ok": False, "error": f"文件过大，上限 10MB，当前文件 {size / 1024 / 1024:.1f}MB"}

    # 解析文件获取预览数据和统计
    ok, result = parse_file(file.stream, file.filename)
    if not ok:
        return {"ok": False, "error": result}

    # 重新读取全量数据存入 session
    try:
        ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
        file.stream.seek(0)
        if ext == "csv":
            df_all = pd.read_csv(file.stream)
        elif ext in ("xls", "xlsx"):
            df_all = pd.read_excel(file.stream)
        elif ext == "json":
            df_all = pd.read_json(file.stream)
        else:
            df_all = pd.read_csv(file.stream, sep="\t")

        # 处理 datetime 和 NaN（与 parse_file 保持一致）
        df_all = sanitize_dataframe(df_all)

        session["data"] = {
            "columns": result["columns"],
            "dtypes": result["dtypes"],
            "all_rows": df_all.values.tolist(),
            "total_rows": result["total_rows"],
            "filename": result["filename"],
        }
    except Exception as e:
        return {"ok": False, "error": f"文件写入缓存失败: {str(e)}"}

    result["ok"] = True
    return result

@app.route("/api/clean", methods=["POST"])
def api_clean():
    """数据清洗：删除空值行 或 删除重复行（通过 action 参数区分）"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    data = session.get("data")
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

    # 更新 session 中的清洗后数据
    session["data"] = {
        "columns": df.columns.tolist(),
        "dtypes": [str(dt) for dt in df.dtypes.tolist()],
        "all_rows": df.values.tolist(),
        "total_rows": len(df),
        "filename": data["filename"],
    }

    # 重新计算数值列统计
    numeric_cols = df.select_dtypes(include=["int64", "float64"]).columns
    stats = {}
    for col in numeric_cols:
        col_data = df[col].dropna()
        if len(col_data) > 0:
            stats[str(col)] = {
                "min": round(float(col_data.min()), 2),
                "max": round(float(col_data.max()), 2),
                "mean": round(float(col_data.mean()), 2),
                "nulls": int(df[col].isna().sum()),
            }

    preview_rows = min(len(df), 50)
    return {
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
        "preview_rows": preview_rows,
        "filename": data["filename"],
    }

@app.route("/api/export")
def api_export():
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    data = session.get("data")
    if not data:
        return {"ok": False, "error": "无数据可导出"}, 400

    fmt = request.args.get("format", "csv").lower()
    df = pd.DataFrame(data["all_rows"], columns=data["columns"])

    filename = data.get("filename", "data")
    base_name = filename.rsplit(".", 1)[0] if "." in filename else filename

    if fmt == "xlsx":
        buf = io.BytesIO()
        df.to_excel(buf, index=False, engine="openpyxl")
        buf.seek(0)
        return send_file(
            buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=f"{base_name}.xlsx",
        )
    else:
        buf = io.StringIO()
        df.to_csv(buf, index=False)
        buf.seek(0)
        return send_file(
            io.BytesIO(buf.getvalue().encode("utf-8")),
            mimetype="text/csv",
            as_attachment=True,
            download_name=f"{base_name}.csv",
        )

@app.route("/logout")
def logout():
    session.pop("username", None)
    return redirect("/")

if __name__ == "__main__":
    app.run(debug=True)