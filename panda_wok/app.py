import os
from datetime import datetime
from dotenv import load_dotenv
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, jsonify
)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from sqlalchemy import func, desc, or_
from urllib.parse import quote

load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "devkey")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///panda_wok.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["UPLOAD_FOLDER"] = os.path.join("static", "uploads")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

db = SQLAlchemy(app)


# =========================
# MODELOS
# =========================
class SiteSetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    store_name = db.Column(db.String(120), default="Panda Wok")
    tagline = db.Column(db.String(255), default="Wok, sushi y sabores orientales")
    logo = db.Column(db.String(255), nullable=True)
    cover_title = db.Column(db.String(255), default="Panda Wok")
    cover_subtitle = db.Column(
        db.String(255),
        default="Delivery rápido · Menú online · Pedí fácil"
    )


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    sort_order = db.Column(db.Integer, default=0)
    active = db.Column(db.Boolean, default=True)
    products = db.relationship("Product", backref="category", lazy=True)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("category.id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Float, nullable=False)
    image = db.Column(db.String(255), nullable=True)
    active = db.Column(db.Boolean, default=True)
    featured = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(120), nullable=False)
    customer_phone = db.Column(db.String(50), nullable=False)
    customer_address = db.Column(db.String(255), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(50), default="Pendiente")
    total = db.Column(db.Float, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    items = db.relationship(
        "OrderItem",
        backref="order",
        lazy=True,
        cascade="all, delete-orphan"
    )


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    product_name = db.Column(db.String(120), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Float, nullable=False)
    subtotal = db.Column(db.Float, nullable=False)


# =========================
# HELPERS
# =========================
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def admin_logged_in():
    return session.get("admin_logged_in", False)


def get_cart():
    return session.get("cart", {})


def cart_count():
    return sum(item["quantity"] for item in get_cart().values())


def cart_total():
    return sum(item["price"] * item["quantity"] for item in get_cart().values())


def get_settings():
    settings = SiteSetting.query.first()
    if not settings:
        settings = SiteSetting()
        db.session.add(settings)
        db.session.commit()
    return settings


def format_elapsed(dt):
    now = datetime.utcnow()
    delta = now - dt
    total_seconds = int(delta.total_seconds())

    if total_seconds < 60:
        return "Hace unos segundos"

    minutes = total_seconds // 60
    if minutes < 60:
        return f"Hace {minutes} min"

    hours = minutes // 60
    if hours < 24:
        return f"Hace {hours} h"

    days = hours // 24
    return f"Hace {days} d"


@app.context_processor
def inject_globals():
    settings = get_settings()
    return {
        "cart_count": cart_count(),
        "cart_total": cart_total(),
        "site_settings": settings
    }


def seed_data():
    settings = SiteSetting.query.first()
    if not settings:
        settings = SiteSetting(
            store_name="Panda Wok",
            tagline="Wok, sushi y sabores orientales",
            cover_title="Panda Wok",
            cover_subtitle="Delivery rápido · Menú online · Pedí fácil"
        )
        db.session.add(settings)
        db.session.commit()

    if Category.query.count() == 0:
        cat1 = Category(name="Wok", sort_order=1, active=True)
        cat2 = Category(name="Sushi", sort_order=2, active=True)
        cat3 = Category(name="Bebidas", sort_order=3, active=True)

        db.session.add_all([cat1, cat2, cat3])
        db.session.commit()

        products = [
            Product(
                category_id=cat1.id,
                name="Wok de Pollo",
                description="Pollo salteado con vegetales frescos y salsa especial.",
                price=8500,
                active=True,
                featured=True
            ),
            Product(
                category_id=cat1.id,
                name="Wok de Carne",
                description="Tiras de carne con verduras crocantes y arroz.",
                price=9200,
                active=True,
                featured=True
            ),
            Product(
                category_id=cat2.id,
                name="Roll Clásico x10",
                description="Roll fresco con queso crema y salmón.",
                price=7800,
                active=True,
                featured=False
            ),
            Product(
                category_id=cat3.id,
                name="Gaseosa 1.5L",
                description="Bebida para acompañar tu pedido.",
                price=3200,
                active=True,
                featured=False
            ),
        ]

        db.session.add_all(products)
        db.session.commit()


def initialize_database():
    with app.app_context():
        db.create_all()
        seed_data()


# =========================
# STORE
# =========================
@app.route("/")
def store():
    q = request.args.get("q", "").strip()
    settings = get_settings()

    categories = Category.query.filter_by(active=True).order_by(
        Category.sort_order.asc(),
        Category.name.asc()
    ).all()

    products_query = Product.query.filter_by(active=True)

    if q:
        search_term = f"%{q}%"
        products_query = products_query.filter(
            or_(
                Product.name.ilike(search_term),
                Product.description.ilike(search_term)
            )
        )

    products = products_query.order_by(Product.created_at.desc()).all()

    grouped_products = {}
    for category in categories:
        grouped_products[category.id] = [
            p for p in products if p.category_id == category.id
        ]

    featured_products = Product.query.filter_by(
        active=True,
        featured=True
    ).order_by(Product.created_at.desc()).limit(8).all()

    best_sellers = (
        db.session.query(
            Product,
            func.coalesce(func.sum(OrderItem.quantity), 0).label("sold_qty")
        )
        .outerjoin(OrderItem, OrderItem.product_name == Product.name)
        .filter(Product.active == True)
        .group_by(Product.id)
        .order_by(desc("sold_qty"), Product.created_at.desc())
        .limit(8)
        .all()
    )

    best_seller_products = [row[0] for row in best_sellers if row[0] is not None]

    if not best_seller_products:
        best_seller_products = featured_products[:]

    return render_template(
        "store.html",
        categories=categories,
        grouped_products=grouped_products,
        featured_products=featured_products,
        best_seller_products=best_seller_products,
        q=q,
        settings=settings
    )


@app.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    product = Product.query.get_or_404(product_id)
    quantity = int(request.form.get("quantity", 1))

    cart = get_cart()
    pid = str(product.id)

    if pid in cart:
        cart[pid]["quantity"] += quantity
    else:
        cart[pid] = {
            "name": product.name,
            "price": product.price,
            "quantity": quantity,
            "image": product.image
        }

    session["cart"] = cart
    flash(f"{product.name} agregado al carrito", "success")
    return redirect(request.referrer or url_for("store"))


@app.route("/cart")
def view_cart():
    return render_template("cart.html", cart=get_cart())


@app.route("/update-cart/<product_id>", methods=["POST"])
def update_cart(product_id):
    cart = get_cart()
    if product_id in cart:
        quantity = int(request.form.get("quantity", 1))
        if quantity <= 0:
            del cart[product_id]
        else:
            cart[product_id]["quantity"] = quantity
        session["cart"] = cart
    return redirect(url_for("view_cart"))


@app.route("/remove-from-cart/<product_id>", methods=["POST"])
def remove_from_cart(product_id):
    cart = get_cart()
    if product_id in cart:
        del cart[product_id]
        session["cart"] = cart
    return redirect(url_for("view_cart"))


@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    cart = get_cart()
    if not cart:
        flash("Tu carrito está vacío", "warning")
        return redirect(url_for("store"))

    settings = get_settings()

    if request.method == "POST":
        customer_name = request.form.get("customer_name", "").strip()
        customer_phone = request.form.get("customer_phone", "").strip()
        customer_address = request.form.get("customer_address", "").strip()
        payment_method = request.form.get("payment_method", "cash").strip()
        notes = request.form.get("notes", "").strip()

        if not customer_name or not customer_phone or not customer_address:
            flash("Completá nombre, teléfono y dirección", "danger")
            return redirect(url_for("checkout"))

        order_status = "Pendiente de pago" if payment_method == "transfer" else "Pendiente"

        order = Order(
            customer_name=customer_name,
            customer_phone=customer_phone,
            customer_address=customer_address,
            notes=notes,
            status=order_status,
            total=cart_total()
        )
        db.session.add(order)
        db.session.flush()

        detail_lines = []
        for item in cart.values():
            subtotal = item["price"] * item["quantity"]
            detail_lines.append(f"- {item['name']} x{item['quantity']} = ${subtotal:.0f}")

            db.session.add(OrderItem(
                order_id=order.id,
                product_name=item["name"],
                quantity=item["quantity"],
                unit_price=item["price"],
                subtotal=subtotal
            ))

        db.session.commit()
        session["cart"] = {}

        payment_text = "Transferencia" if payment_method == "transfer" else "Efectivo"

        message_lines = [
            f"Hola! Quiero hacer un pedido en {settings.store_name}",
            "",
            f"Pedido #{order.id}",
            f"Nombre: {customer_name}",
            f"Tel: {customer_phone}",
            f"Dirección: {customer_address}",
            "",
            "Detalle:",
            *detail_lines,
            "",
            f"Total: ${order.total:.0f}",
            f"Forma de pago: {payment_text}"
        ]

        if notes:
            message_lines.extend(["", f"Observaciones: {notes}"])

        if payment_method == "transfer":
            message_lines.extend([
                "",
                "Datos para transferir:",
                "Alias: pandawok",
                "Titular: Luciano Chen",
                "Banco: Lemon",
                "",
                "Envia el comprobante por whatsapp"
            ])

        message = "\n".join(message_lines)
        whatsapp_number = "5493417826323"
        encoded_message = quote(message)

        return redirect(f"https://wa.me/{whatsapp_number}?text={encoded_message}")

    return render_template("checkout.html", cart=cart, settings=settings)


@app.route("/order-success/<int:order_id>")
def order_success(order_id):
    order = Order.query.get_or_404(order_id)
    return render_template("order_success.html", order=order)


# =========================
# ADMIN AUTH
# =========================
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        admin_user = os.getenv("ADMIN_USER", "admin")
        admin_pass = os.getenv("ADMIN_PASS", "1234")

        if username == admin_user and password == admin_pass:
            session["admin_logged_in"] = True
            flash("Sesión iniciada", "success")
            return redirect(url_for("admin_dashboard"))

        flash("Usuario o contraseña incorrectos", "danger")

    return render_template("admin/login.html")


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    flash("Sesión cerrada", "info")
    return redirect(url_for("admin_login"))


# =========================
# ADMIN DASHBOARD
# =========================
@app.route("/admin")
def admin_dashboard():
    if not admin_logged_in():
        return redirect(url_for("admin_login"))

    categories = Category.query.order_by(Category.sort_order.asc(), Category.name.asc()).all()
    products = Product.query.order_by(Product.created_at.desc()).all()
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(10).all()
    settings = get_settings()

    return render_template(
        "admin/dashboard.html",
        categories=categories,
        products=products,
        recent_orders=recent_orders,
        settings=settings
    )


@app.route("/admin/settings", methods=["GET", "POST"])
def admin_settings():
    if not admin_logged_in():
        return redirect(url_for("admin_login"))

    settings = get_settings()

    if request.method == "POST":
        settings.store_name = request.form.get("store_name", "").strip() or "Panda Wok"
        settings.tagline = request.form.get("tagline", "").strip() or "Wok, sushi y sabores orientales"
        settings.cover_title = request.form.get("cover_title", "").strip() or settings.store_name
        settings.cover_subtitle = request.form.get("cover_subtitle", "").strip() or "Delivery rápido · Menú online · Pedí fácil"

        logo_file = request.files.get("logo")
        if logo_file and logo_file.filename:
            if allowed_file(logo_file.filename):
                filename = secure_filename(logo_file.filename)
                saved_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{filename}"
                logo_file.save(os.path.join(app.config["UPLOAD_FOLDER"], saved_name))
                settings.logo = saved_name
            else:
                flash("El logo debe ser png, jpg, jpeg o webp", "danger")
                return redirect(url_for("admin_settings"))

        db.session.commit()
        flash("Configuración actualizada", "success")
        return redirect(url_for("admin_settings"))

    return render_template("admin/settings.html", settings=settings)


# =========================
# CATEGORY CRUD
# =========================
@app.route("/admin/categories/new", methods=["GET", "POST"])
def create_category():
    if not admin_logged_in():
        return redirect(url_for("admin_login"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        sort_order = int(request.form.get("sort_order", 0))
        active = request.form.get("active") == "on"

        if not name:
            flash("Completá el nombre de la categoría", "danger")
            return redirect(url_for("create_category"))

        category = Category(name=name, sort_order=sort_order, active=active)
        db.session.add(category)
        db.session.commit()
        flash("Categoría creada", "success")
        return redirect(url_for("admin_dashboard"))

    return render_template("admin/category_form.html", category=None)


@app.route("/admin/categories/edit/<int:category_id>", methods=["GET", "POST"])
def edit_category(category_id):
    if not admin_logged_in():
        return redirect(url_for("admin_login"))

    category = Category.query.get_or_404(category_id)

    if request.method == "POST":
        category.name = request.form.get("name", "").strip()
        category.sort_order = int(request.form.get("sort_order", 0))
        category.active = request.form.get("active") == "on"
        db.session.commit()
        flash("Categoría actualizada", "success")
        return redirect(url_for("admin_dashboard"))

    return render_template("admin/category_form.html", category=category)


@app.route("/admin/categories/delete/<int:category_id>", methods=["POST"])
def delete_category(category_id):
    if not admin_logged_in():
        return redirect(url_for("admin_login"))

    category = Category.query.get_or_404(category_id)

    if Product.query.filter_by(category_id=category.id).count() > 0:
        flash("No podés eliminar una categoría que tiene productos", "danger")
        return redirect(url_for("admin_dashboard"))

    db.session.delete(category)
    db.session.commit()
    flash("Categoría eliminada", "info")
    return redirect(url_for("admin_dashboard"))


# =========================
# PRODUCT CRUD
# =========================
@app.route("/admin/products/new", methods=["GET", "POST"])
def create_product():
    if not admin_logged_in():
        return redirect(url_for("admin_login"))

    categories = Category.query.filter_by(active=True).order_by(Category.sort_order.asc()).all()

    if request.method == "POST":
        category_id = request.form.get("category_id")
        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()
        price = request.form.get("price", "0").strip()
        active = request.form.get("active") == "on"
        featured = request.form.get("featured") == "on"
        image_file = request.files.get("image")

        if not category_id or not name or not description or not price:
            flash("Completá todos los campos obligatorios", "danger")
            return redirect(url_for("create_product"))

        image_name = None
        if image_file and image_file.filename:
            if allowed_file(image_file.filename):
                filename = secure_filename(image_file.filename)
                image_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{filename}"
                image_file.save(os.path.join(app.config["UPLOAD_FOLDER"], image_name))
            else:
                flash("Formato de imagen no permitido", "danger")
                return redirect(url_for("create_product"))

        product = Product(
            category_id=int(category_id),
            name=name,
            description=description,
            price=float(price),
            image=image_name,
            active=active,
            featured=featured
        )
        db.session.add(product)
        db.session.commit()
        flash("Producto creado", "success")
        return redirect(url_for("admin_dashboard"))

    return render_template("admin/product_form.html", product=None, categories=categories)


@app.route("/admin/products/edit/<int:product_id>", methods=["GET", "POST"])
def edit_product(product_id):
    if not admin_logged_in():
        return redirect(url_for("admin_login"))

    product = Product.query.get_or_404(product_id)
    categories = Category.query.order_by(Category.sort_order.asc()).all()

    if request.method == "POST":
        product.category_id = int(request.form.get("category_id"))
        product.name = request.form.get("name", "").strip()
        product.description = request.form.get("description", "").strip()
        product.price = float(request.form.get("price", "0").strip())
        product.active = request.form.get("active") == "on"
        product.featured = request.form.get("featured") == "on"

        image_file = request.files.get("image")
        if image_file and image_file.filename:
            if allowed_file(image_file.filename):
                filename = secure_filename(image_file.filename)
                image_name = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{filename}"
                image_file.save(os.path.join(app.config["UPLOAD_FOLDER"], image_name))
                product.image = image_name
            else:
                flash("Formato de imagen no permitido", "danger")
                return redirect(url_for("edit_product", product_id=product.id))

        db.session.commit()
        flash("Producto actualizado", "success")
        return redirect(url_for("admin_dashboard"))

    return render_template("admin/product_form.html", product=product, categories=categories)


@app.route("/admin/products/delete/<int:product_id>", methods=["POST"])
def delete_product(product_id):
    if not admin_logged_in():
        return redirect(url_for("admin_login"))

    product = Product.query.get_or_404(product_id)
    db.session.delete(product)
    db.session.commit()
    flash("Producto eliminado", "info")
    return redirect(url_for("admin_dashboard"))


# =========================
# ORDERS BOARD
# =========================
@app.route("/admin/orders")
def admin_orders():
    if not admin_logged_in():
        return redirect(url_for("admin_login"))

    all_orders = Order.query.order_by(Order.created_at.desc()).all()

    for order in all_orders:
        order.elapsed_text = format_elapsed(order.created_at)

    new_orders = [o for o in all_orders if o.status in ["Pendiente", "Pendiente de pago"]]
    preparing_orders = [o for o in all_orders if o.status == "En preparación"]
    ready_orders = [o for o in all_orders if o.status == "Listo para entregar"]

    latest_new_order_id = new_orders[0].id if new_orders else 0

    return render_template(
        "admin/orders.html",
        new_orders=new_orders,
        preparing_orders=preparing_orders,
        ready_orders=ready_orders,
        latest_new_order_id=latest_new_order_id
    )


@app.route("/admin/orders/data")
def admin_orders_data():
    if not admin_logged_in():
        return jsonify({"ok": False}), 403

    all_orders = Order.query.order_by(Order.created_at.desc()).all()

    new_orders = [o for o in all_orders if o.status in ["Pendiente", "Pendiente de pago"]]
    preparing_orders = [o for o in all_orders if o.status == "En preparación"]
    ready_orders = [o for o in all_orders if o.status == "Listo para entregar"]

    latest_new_order_id = new_orders[0].id if new_orders else 0

    return jsonify({
        "ok": True,
        "latest_new_order_id": latest_new_order_id,
        "new_count": len(new_orders),
        "preparing_count": len(preparing_orders),
        "ready_count": len(ready_orders)
    })


@app.route("/admin/orders/status/<int:order_id>", methods=["POST"])
def update_order_status(order_id):
    if not admin_logged_in():
        return redirect(url_for("admin_login"))

    order = Order.query.get_or_404(order_id)
    order.status = request.form.get("status", "Pendiente")
    db.session.commit()
    flash("Estado actualizado", "success")
    return redirect(url_for("admin_orders"))


# Inicializar BD también en producción (gunicorn / Render)
initialize_database()

if __name__ == "__main__":
    print("Servidor iniciado en http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=True)
