from flask import Flask, render_template, request, session, redirect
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

@app.route("/logout")
def logout():
    session.pop("username", None)
    return redirect("/")

if __name__ == "__main__":
    app.run(debug=True)