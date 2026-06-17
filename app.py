from flask import Flask, render_template, request, session, redirect, send_file
import pymysql
import pandas as pd
import numpy as np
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

    # 需求1：统计每个字段的缺失值数量（所有列）
    missing = {}
    for col in df.columns:
        null_count = int(df[col].isna().sum())
        missing[str(col)] = {
            "nulls": null_count,
            "rate": round(null_count / total_rows * 100, 2) if total_rows > 0 else 0,
        }

    # 需求2：统计数值型字段的最大值、最小值、平均值（增强版：+中位数、标准差、四分位数）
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

    # 识别数值列和分类列（用于前端下拉选择器）
    numeric_column_names = [str(c) for c in numeric_cols]
    categorical_cols = []
    for col in df.columns:
        if df[col].dtype == "object":
            categorical_cols.append(str(col))
        elif df[col].dtype in ("int64", "float64") and df[col].nunique() <= 15:
            categorical_cols.append(str(col))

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
    }

def get_df_from_session():
    """从 session 中重建 DataFrame，若没有数据则返回 None"""
    data = session.get("data")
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
            "missing": result["missing"],
            "numeric_columns": result["numeric_columns"],
            "categorical_columns": result["categorical_columns"],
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

    # 重新计算数值列统计
    stats, missing, numeric_columns, categorical_columns = build_stats_and_missing(df)

    # 更新 session 中的清洗后数据
    session["data"] = {
        "columns": df.columns.tolist(),
        "dtypes": [str(dt) for dt in df.dtypes.tolist()],
        "all_rows": df.values.tolist(),
        "total_rows": len(df),
        "filename": data["filename"],
        "missing": missing,
        "numeric_columns": numeric_columns,
        "categorical_columns": categorical_columns,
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
        "missing": missing,
        "numeric_columns": numeric_columns,
        "categorical_columns": categorical_columns,
        "preview_rows": preview_rows,
        "filename": data["filename"],
    }

# ========== 需求1：缺失值统计 API ==========
@app.route("/api/missing")
def api_missing():
    """返回每个字段的缺失值数量和缺失率"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    data = session.get("data")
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
    """根据某个字段进行筛选或排序"""
    if "username" not in session:
        return {"ok": False, "error": "请先登录"}, 401

    df = get_df_from_session()
    if df is None:
        return {"ok": False, "error": "无数据"}, 400

    body = request.json or {}
    conditions = body.get("conditions", [])
    sort_by = body.get("sort_by", "")
    sort_order = body.get("sort_order", "asc")

    # 应用筛选条件
    removed_count = 0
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

    before_sort = len(df)

    # 排序
    if sort_by and sort_by in df.columns:
        df = df.sort_values(by=sort_by, ascending=(sort_order == "asc"))
        # 重置索引
        df = df.reset_index(drop=True)

    # 处理数据类型
    df = sanitize_dataframe(df)

    preview_rows = min(len(df), 50)
    stats, missing, numeric_columns, categorical_columns = build_stats_and_missing(df)

    return {
        "ok": True,
        "filtered_count": len(df),
        "original_count": len(pd.DataFrame(session["data"]["all_rows"], columns=session["data"]["columns"])),
        "columns": df.columns.tolist(),
        "dtypes": [str(dt) for dt in df.dtypes.tolist()],
        "rows": df.values.tolist()[:preview_rows],
        "total_rows": len(df),
        "stats": stats,
        "missing": missing,
        "preview_rows": preview_rows,
    }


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
    k = int(body.get("k", 3))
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

    return {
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