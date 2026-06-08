from flask import Flask
app = Flask(__name__)
@app.route("/")

def index():
    return """
    <h1>人工智能应用开发</h1>
    <button onclick="alert('你好')">点击测试</button>
    """
if __name__ == "__main__":
    app.run(debug=True)