"""
Marla Perfumaria - backend Flask
Loja pública em '/' e painel administrativo isolado em '/admin'.
Persistência simples em JSON (data/store.json) - sem necessidade de banco externo.

Contas de cliente: cadastro/login por e-mail+senha, com opção de "Entrar com Google"
(precisa configurar GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET - veja o README).
Painel admin: bloqueado para acessos vindos de celular (checagem de User-Agent).
"""
import json
import os
import re
import time
import uuid
from functools import wraps
from pathlib import Path

from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "store.json"
UPLOAD_FOLDER = BASE_DIR / "static" / "uploads"
ALLOWED_EXT = {"png", "jpg", "jpeg", "webp"}

app = Flask(__name__)
app.secret_key = "marla-troque-esta-chave-em-producao"
app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024  # 6MB por upload

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_LOGIN_ENABLED = bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)

oauth = None
if GOOGLE_LOGIN_ENABLED:
    from authlib.integrations.flask_client import OAuth
    oauth = OAuth(app)
    oauth.register(
        name="google",
        client_id=GOOGLE_CLIENT_ID,
        client_secret=GOOGLE_CLIENT_SECRET,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )

MOBILE_UA = re.compile(r"Mobi|Android|iPhone|iPad|iPod", re.I)


# ---------------------------------------------------------------------------
# Camada de dados (JSON simples - fácil de trocar por um banco depois)
# ---------------------------------------------------------------------------
def load_data():
    with open(DATA_FILE, encoding="utf-8") as f:
        return json.load(f)


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXT


def save_upload(file_storage, prefix):
    """Salva uma imagem enviada (produto ou foto de perfil) e devolve o nome do arquivo."""
    if not file_storage or file_storage.filename == "":
        return None
    if not allowed_file(file_storage.filename):
        return None
    ext = file_storage.filename.rsplit(".", 1)[1].lower()
    filename = secure_filename(f"{prefix}-{int(time.time())}.{ext}")
    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    file_storage.save(UPLOAD_FOLDER / filename)
    return filename


def save_product_image(file_storage, pid):
    return save_upload(file_storage, pid)


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if MOBILE_UA.search(request.headers.get("User-Agent", "")):
            return render_template("admin/desktop_only.html"), 403
        if not session.get("admin_logged"):
            return redirect(url_for("admin_login"))
        return view(*args, **kwargs)
    return wrapper


def customer_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not session.get("customer_id"):
            return redirect(url_for("account_login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def current_customer(data=None):
    data = data or load_data()
    cid = session.get("customer_id")
    if not cid:
        return None
    return next((u for u in data["users"] if u["id"] == cid), None)


@app.context_processor
def inject_customer():
    return {"current_customer": current_customer(), "google_login_enabled": GOOGLE_LOGIN_ENABLED}


# ---------------------------------------------------------------------------
# LOJA (público)
# ---------------------------------------------------------------------------
@app.route("/")
def store():
    data = load_data()
    families = sorted({p["family"] for p in data["products"]})
    return render_template(
        "store.html",
        products=data["products"],
        families=families,
        settings=data["settings"],
    )


@app.route("/api/checkout", methods=["POST"])
def api_checkout():
    payload = request.get_json(force=True, silent=True) or {}
    if not payload.get("name") or not payload.get("phone") or not payload.get("items"):
        return jsonify({"ok": False, "error": "Dados incompletos"}), 400

    data = load_data()
    address = payload.get("address", {})
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    order = {
        "id": "MP" + str(int(time.time()))[-6:],
        "date": now,
        "customer": payload.get("name", ""),
        "phone": payload.get("phone", ""),
        "email": payload.get("email", ""),
        "customer_id": session.get("customer_id"),
        "address": {
            "street": address.get("street", ""),
            "number": address.get("number", ""),
            "neighborhood": address.get("neighborhood", ""),
            "city": address.get("city", ""),
            "state": address.get("state", ""),
            "zip": address.get("zip", ""),
        },
        "items": payload.get("items", []),
        "payment": payload.get("payment", ""),
        "total": round(float(payload.get("total", 0)), 2),
        "status": "Pendente",
        "status_history": [{"status": "Pendente", "date": now}],
    }
    data["orders"].insert(0, order)
    save_data(data)
    return jsonify({"ok": True, "order_id": order["id"]})


# ---------------------------------------------------------------------------
# CONTAS DE CLIENTE (cadastro, login, perfil, pedidos)
# ---------------------------------------------------------------------------
@app.route("/conta/cadastro", methods=["GET", "POST"])
def account_signup():
    error = None
    if request.method == "POST":
        data = load_data()
        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip().lower()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not username or not email or not password:
            error = "Preencha todos os campos."
        elif any(u["email"] == email for u in data["users"]):
            error = "Já existe uma conta com esse e-mail."
        elif any(u["username"] == username for u in data["users"]):
            error = "Esse nome de usuário já está em uso."
        else:
            uid = "u" + uuid.uuid4().hex[:8]
            user = {
                "id": uid,
                "name": name,
                "username": username,
                "email": email,
                "password_hash": generate_password_hash(password),
                "photo": save_upload(request.files.get("photo"), uid),
                "status": "Ativo",
                "provider": "local",
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            }
            data["users"].append(user)
            save_data(data)
            session["customer_id"] = uid
            return redirect(request.args.get("next") or url_for("store"))
    return render_template("account/signup.html", error=error)


@app.route("/conta/entrar", methods=["GET", "POST"])
def account_login():
    error = None
    if request.method == "POST":
        data = load_data()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = next((u for u in data["users"] if u["email"] == email and u.get("provider") == "local"), None)
        if not user or not check_password_hash(user["password_hash"], password):
            error = "E-mail ou senha incorretos."
        elif user["status"] == "Bloqueado":
            error = "Esta conta foi bloqueada pela loja. Fale com o suporte."
        else:
            session["customer_id"] = user["id"]
            return redirect(request.args.get("next") or url_for("store"))
    return render_template("account/login.html", error=error)


@app.route("/conta/sair")
def account_logout():
    session.pop("customer_id", None)
    return redirect(url_for("store"))


@app.route("/conta/google")
def account_google_login():
    if not GOOGLE_LOGIN_ENABLED:
        return render_template("account/google_not_configured.html")
    redirect_uri = url_for("account_google_callback", _external=True)
    return oauth.google.authorize_redirect(redirect_uri)


@app.route("/conta/google/callback")
def account_google_callback():
    if not GOOGLE_LOGIN_ENABLED:
        return redirect(url_for("account_login"))
    token = oauth.google.authorize_access_token()
    info = token.get("userinfo") or oauth.google.parse_id_token(token)
    email = (info.get("email") or "").lower()
    data = load_data()
    user = next((u for u in data["users"] if u["email"] == email), None)
    if not user:
        uid = "u" + uuid.uuid4().hex[:8]
        base_username = re.sub(r"[^a-z0-9]", "", email.split("@")[0].lower()) or "cliente"
        username = base_username
        n = 1
        while any(u["username"] == username for u in data["users"]):
            n += 1
            username = f"{base_username}{n}"
        user = {
            "id": uid,
            "name": info.get("name", email.split("@")[0]),
            "username": username,
            "email": email,
            "password_hash": None,
            "photo": None,
            "photo_url": info.get("picture"),
            "status": "Ativo",
            "provider": "google",
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        data["users"].append(user)
        save_data(data)
    if user["status"] == "Bloqueado":
        return render_template("account/login.html", error="Esta conta foi bloqueada pela loja. Fale com o suporte.")
    session["customer_id"] = user["id"]
    return redirect(url_for("store"))


@app.route("/conta/perfil", methods=["GET", "POST"])
@customer_required
def account_profile():
    data = load_data()
    user = current_customer(data)
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        if username and username != user["username"] and any(u["username"] == username for u in data["users"]):
            return render_template("account/profile.html", user=user, error="Esse nome de usuário já está em uso.")
        user["name"] = request.form.get("name", "").strip() or user["name"]
        if username:
            user["username"] = username
        new_photo = save_upload(request.files.get("photo"), user["id"])
        if new_photo:
            user["photo"] = new_photo
        save_data(data)
        return render_template("account/profile.html", user=user, success="Perfil atualizado com sucesso.")
    return render_template("account/profile.html", user=user)


@app.route("/conta/pedidos")
@customer_required
def account_orders():
    data = load_data()
    user = current_customer(data)
    my_orders = [o for o in data["orders"] if o.get("customer_id") == user["id"]]
    return render_template("account/orders.html", orders=my_orders)


# ---------------------------------------------------------------------------
# RASTREIO DE PEDIDO (público, por número + telefone)
# ---------------------------------------------------------------------------
@app.route("/rastrear", methods=["GET", "POST"])
def track_order():
    order = None
    error = None
    if request.method == "POST":
        order_id = request.form.get("order_id", "").strip().upper()
        phone = request.form.get("phone", "").strip()
        data = load_data()
        order = next((o for o in data["orders"] if o["id"].upper() == order_id and o["phone"] == phone), None)
        if not order:
            error = "Pedido não encontrado. Confira o número e o telefone informados."
    return render_template("track.html", order=order, error=error)


# ---------------------------------------------------------------------------
# ADMIN - autenticação
# ---------------------------------------------------------------------------
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if MOBILE_UA.search(request.headers.get("User-Agent", "")):
        return render_template("admin/desktop_only.html"), 403
    data = load_data()
    error = None
    if request.method == "POST":
        if request.form.get("password") == data["settings"].get("admin_password", "marla123"):
            session["admin_logged"] = True
            return redirect(url_for("admin_dashboard"))
        error = "Senha incorreta. Tente novamente."
    return render_template("admin/login.html", error=error)


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_logged", None)
    return redirect(url_for("admin_login"))


@app.route("/admin")
@admin_required
def admin_root():
    return redirect(url_for("admin_dashboard"))


# ---------------------------------------------------------------------------
# ADMIN - dashboard
# ---------------------------------------------------------------------------
@app.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    data = load_data()
    total_sales = sum(o["total"] for o in data["orders"])
    low_stock = sum(1 for p in data["products"] if p["stock"] < 10)
    return render_template(
        "admin/dashboard.html",
        products=data["products"],
        orders=data["orders"][:6],
        total_sales=total_sales,
        low_stock=low_stock,
    )


# ---------------------------------------------------------------------------
# ADMIN - produtos (com upload de foto real)
# ---------------------------------------------------------------------------
@app.route("/admin/produtos")
@admin_required
def admin_products():
    data = load_data()
    return render_template("admin/products.html", products=data["products"])


@app.route("/admin/produtos/novo", methods=["GET", "POST"])
@admin_required
def admin_product_new():
    if request.method == "POST":
        data = load_data()
        pid = "p" + uuid.uuid4().hex[:8]
        product = {
            "id": pid,
            "name": request.form.get("name", "").strip(),
            "family": request.form.get("family"),
            "cat": request.form.get("cat"),
            "price": float(request.form.get("price") or 0),
            "stock": int(request.form.get("stock") or 0),
            "desc": request.form.get("desc", "").strip(),
            "top": request.form.get("top", "").strip(),
            "heart": request.form.get("heart", "").strip(),
            "base": request.form.get("base", "").strip(),
            "image": save_product_image(request.files.get("image"), pid),
        }
        data["products"].append(product)
        save_data(data)
        return redirect(url_for("admin_products"))
    return render_template("admin/product_form.html", product=None)


@app.route("/admin/produtos/<pid>/editar", methods=["GET", "POST"])
@admin_required
def admin_product_edit(pid):
    data = load_data()
    product = next((p for p in data["products"] if p["id"] == pid), None)
    if not product:
        return redirect(url_for("admin_products"))
    if request.method == "POST":
        product["name"] = request.form.get("name", "").strip()
        product["family"] = request.form.get("family")
        product["cat"] = request.form.get("cat")
        product["price"] = float(request.form.get("price") or 0)
        product["stock"] = int(request.form.get("stock") or 0)
        product["desc"] = request.form.get("desc", "").strip()
        product["top"] = request.form.get("top", "").strip()
        product["heart"] = request.form.get("heart", "").strip()
        product["base"] = request.form.get("base", "").strip()
        new_image = save_product_image(request.files.get("image"), pid)
        if new_image:
            product["image"] = new_image
        save_data(data)
        return redirect(url_for("admin_products"))
    return render_template("admin/product_form.html", product=product)


@app.route("/admin/produtos/<pid>/excluir", methods=["POST"])
@admin_required
def admin_product_delete(pid):
    data = load_data()
    data["products"] = [p for p in data["products"] if p["id"] != pid]
    save_data(data)
    return redirect(url_for("admin_products"))


# ---------------------------------------------------------------------------
# ADMIN - pedidos
# ---------------------------------------------------------------------------
@app.route("/admin/pedidos")
@admin_required
def admin_orders():
    data = load_data()
    return render_template("admin/orders.html", orders=data["orders"])


@app.route("/admin/pedidos/<oid>/status", methods=["POST"])
@admin_required
def admin_order_status(oid):
    data = load_data()
    order = next((o for o in data["orders"] if o["id"] == oid), None)
    if order:
        new_status = request.form.get("status", order["status"])
        if new_status != order["status"]:
            order["status"] = new_status
            order.setdefault("status_history", []).append({
                "status": new_status,
                "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
            })
            save_data(data)
    return redirect(url_for("admin_orders"))


# ---------------------------------------------------------------------------
# ADMIN - clientes (aprovar / bloquear quem acessa a loja)
# ---------------------------------------------------------------------------
@app.route("/admin/clientes")
@admin_required
def admin_customers():
    data = load_data()
    return render_template("admin/customers.html", customers=data["users"])


@app.route("/admin/clientes/<uid>/status", methods=["POST"])
@admin_required
def admin_customer_status(uid):
    data = load_data()
    user = next((u for u in data["users"] if u["id"] == uid), None)
    if user:
        user["status"] = "Bloqueado" if user["status"] == "Ativo" else "Ativo"
        save_data(data)
    return redirect(url_for("admin_customers"))


# ---------------------------------------------------------------------------
# ADMIN - configurações
# ---------------------------------------------------------------------------
@app.route("/admin/configuracoes", methods=["GET", "POST"])
@admin_required
def admin_settings():
    data = load_data()
    if request.method == "POST":
        data["settings"]["store_name"] = request.form.get("store_name", "").strip() or data["settings"]["store_name"]
        data["settings"]["whatsapp"] = request.form.get("whatsapp", "").strip()
        new_pass = request.form.get("new_password", "").strip()
        if new_pass:
            data["settings"]["admin_password"] = new_pass
        save_data(data)
    return render_template("admin/settings.html", settings=data["settings"])


if __name__ == "__main__":
    UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
    app.run(debug=True, host="0.0.0.0", port=5000)
