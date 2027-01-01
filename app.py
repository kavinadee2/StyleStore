
import os
import csv
import io
from dotenv import load_dotenv
from decimal import Decimal
from flask import Flask, render_template, make_response
from datetime import date, timedelta

from flask import (
    Flask,
    render_template,
    redirect,
    url_for,
    session,
    request,
    flash
)
from db import get_db_connection

from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

# Load environment variables
load_dotenv()

app = Flask(__name__)

# Configure Flask session security
app.secret_key = os.environ["FLASK_SECRET_KEY"]

def login_required(route_function):

    @wraps(route_function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            flash("Please login to continue.", "error")
            return redirect(url_for("login"))

        return route_function(*args, **kwargs)

    return wrapper

def admin_required(route_function):

    @wraps(route_function)
    def wrapper(*args, **kwargs):

        if "user_id" not in session:
            flash("Please login to continue.", "error")
            return redirect(url_for("login"))

        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute(
            "SELECT role FROM users WHERE id = %s",
            (session["user_id"],)
        )

        user = cursor.fetchone()

        cursor.close()
        connection.close()

        if not user or user["role"] != "admin":
            flash("Access denied. Admins only.", "error")
            return redirect(url_for("home"))

        return route_function(*args, **kwargs)

    return wrapper


@app.route("/")
def home():
    connection = get_db_connection()

    cursor = connection.cursor(dictionary=True)
    cursor.execute("SELECT * FROM products")
    products = cursor.fetchall()

    cursor.close()
    connection.close()

    cart = session.get("cart", {})
    cart_count = sum(cart.values())

    return render_template(
    "index.html",
    products=products,
    cart_count=cart_count
)


@app.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        "SELECT id FROM products WHERE id = %s",
        (product_id,)
    )

    product = cursor.fetchone()

    cursor.close()
    connection.close()

    if product is None:
        return "Product not found", 404

    cart = session.get("cart", {})

    product_key = str(product_id)
    cart[product_key] = cart.get(product_key, 0) + 1

    session["cart"] = cart

    return redirect(url_for("home"))


@app.route("/cart")
#@login_required # i allowed users to view the cart without logging in
def cart():

    # Get cart from Flask session
    cart_data = session.get("cart", {})

    cart_items = []
    total = Decimal("0.00")

    if cart_data:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)

        cursor.execute("SELECT * FROM products")
        products = cursor.fetchall()

        cursor.close()
        connection.close()

        # Create a dictionary using product IDs
        product_dict = {
            str(product["id"]): product
            for product in products
        }

        # Get products saved in the cart
        for product_id, quantity in cart_data.items():

            product = product_dict.get(str(product_id))

            if product:
                item = product.copy()

                item["quantity"] = quantity

                price = Decimal(str(product["price"]))
                item["subtotal"] = price * quantity

                total += item["subtotal"]

                cart_items.append(item)

    return render_template(
        "cart.html",
        cart_items=cart_items,
        total=total
    )

@app.route("/increase-quantity/<int:product_id>", methods=["POST"])
def increase_quantity(product_id):

    cart = session.get("cart", {})
    product_key = str(product_id)

    if product_key in cart:
        cart[product_key] += 1

    session["cart"] = cart

    return redirect(url_for("cart"))


@app.route("/decrease-quantity/<int:product_id>", methods=["POST"])
def decrease_quantity(product_id):

    cart = session.get("cart", {})
    product_key = str(product_id)

    if product_key in cart:
        cart[product_key] -= 1

        if cart[product_key] <= 0:
            del cart[product_key]

    session["cart"] = cart

    return redirect(url_for("cart"))

@app.route("/remove-from-cart/<int:product_id>", methods=["POST"])
def remove_from_cart(product_id):
    cart = session.get("cart", {})
    product_key = str(product_id)

    if product_key in cart:
        del cart[product_key]

    session["cart"] = cart

    return redirect(url_for("cart"))

@app.route("/clear-cart", methods=["POST"])
def clear_cart():
    session["cart"] = {}
    return redirect(url_for("cart"))



@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form["name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        if not name or not email or len(password) < 8:
            flash("Please enter valid details. Password must be at least 8 characters.", "error")
            return redirect(url_for("register"))

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            cursor.execute(
                "SELECT id FROM users WHERE email = %s",
                (email,)
            )

            existing_user = cursor.fetchone()

            if existing_user:
                flash("This email is already registered.", "error")
                return redirect(url_for("register"))

            hashed_password = generate_password_hash(password)

            cursor.execute(
                """
                INSERT INTO users (name, email, password)
                VALUES (%s, %s, %s)
                """,
                (name, email, hashed_password)
            )

            connection.commit()

            flash("Registration successful! Your account has been created.", "success")
            return redirect(url_for("home"))

        except Exception:
            if connection:
                connection.rollback()

            flash("Registration failed. Please try again.", "error")
            return redirect(url_for("register"))

        finally:
            if cursor:
                cursor.close()

            if connection:
                connection.close()

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"].strip().lower()
        password = request.form["password"]

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            cursor.execute(
                "SELECT * FROM users WHERE email = %s",
                (email,)
            )

            user = cursor.fetchone()

            if user and check_password_hash(user["password"], password):

                session["user_id"] = user["id"]
                session["user_name"] = user["name"]

                flash("Login successful! Welcome back.", "success")
                return redirect(url_for("home"))

            flash("Invalid email or password.", "error")
            return redirect(url_for("login"))

        except Exception:
            flash("Login failed. Please try again.", "error")
            return redirect(url_for("login"))

        finally:
            if cursor:
                cursor.close()

            if connection:
                connection.close()

    return render_template("login.html")

@app.route("/logout")
def logout():

    session.clear()
    flash("You have been logged out successfully.", "success")

    return redirect(url_for("home"))

@app.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():

    cart_data = session.get("cart", {})

    if not cart_data:
        flash("Your shopping cart is empty.", "error")
        return redirect(url_for("cart"))

    if request.method == "POST":

        name = request.form["name"].strip()
        phone = request.form["phone"].strip()
        address = request.form["address"].strip()
        city = request.form["city"].strip()

        if not name or not phone or not address or not city:
            flash("Please complete all delivery details.", "error")
            return redirect(url_for("checkout"))

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor(dictionary=True)

            # Get current product information from database
            cursor.execute("SELECT * FROM products")
            products = cursor.fetchall()

            product_dict = {
                str(product["id"]): product
                for product in products
            }

            total = Decimal("0.00")
            order_items = []

            for product_id, quantity in cart_data.items():

                product = product_dict.get(str(product_id))

                if product is None:
                    raise ValueError("A product in your cart is unavailable.")

                price = Decimal(str(product["price"]))
                subtotal = price * quantity
                total += subtotal

                order_items.append({
                    "product_id": product["id"],
                    "quantity": quantity,
                    "price": price
                })

            # Save order
            cursor.execute(
                """
                INSERT INTO orders
                (user_id, name, phone, address, city, total)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    session["user_id"],
                    name,
                    phone,
                    address,
                    city,
                    total
                )
            )

            order_id = cursor.lastrowid

            # Save order products
            for item in order_items:

                cursor.execute(
                    """
                    INSERT INTO order_items
                    (order_id, product_id, quantity, price)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        order_id,
                        item["product_id"],
                        item["quantity"],
                        item["price"]
                    )
                )

            connection.commit()

            session["cart"] = {}

            flash("Your order has been placed successfully!", "success")
            return redirect(url_for("order_confirmation", order_id=order_id))

        except Exception:
            if connection:
                connection.rollback()

            flash("Unable to place your order. Please try again.", "error")
            return redirect(url_for("checkout"))

        finally:
            if cursor:
                cursor.close()

            if connection:
                connection.close()

    return render_template("checkout.html")

@app.route("/order-confirmation/<int:order_id>")
@login_required
def order_confirmation(order_id):

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get order details
    cursor.execute(
        """
        SELECT * FROM orders
        WHERE id = %s AND user_id = %s
        """,
        (order_id, session["user_id"])
    )

    order = cursor.fetchone()

    if order is None:
        cursor.close()
        connection.close()
        return "Order not found", 404

    # Get ordered products
    cursor.execute(
        """
        SELECT order_items.*, products.name
        FROM order_items
        JOIN products
        ON order_items.product_id = products.id
        WHERE order_items.order_id = %s
        """,
        (order_id,)
    )

    order_items = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "order_confirmation.html",
        order=order,
        order_items=order_items
    )

@app.route("/my-orders")
@login_required
def my_orders():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT *
        FROM orders
        WHERE user_id = %s
        ORDER BY created_at DESC
        """,
        (session["user_id"],)
    )

    orders = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "my_orders.html",
        orders=orders
    )

@app.route("/admin")
@admin_required
def admin_dashboard():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    # Get selected date filter
    date_filter = request.args.get("date_filter", "30days")

    today = date.today()

    if date_filter == "today":
        start_date = today

    elif date_filter == "7days":
        start_date = today - timedelta(days=6)

    elif date_filter == "30days":
        start_date = today - timedelta(days=29)

    else:
        date_filter = "30days"
        start_date = today - timedelta(days=29)

    end_date = today


    # Total products
    cursor.execute("SELECT COUNT(*) AS total_products FROM products")
    products = cursor.fetchone()

    # Total customers
    cursor.execute(
        "SELECT COUNT(*) AS total_customers FROM users WHERE role = 'customer'"
    )
    customers = cursor.fetchone()

    # Total orders
    cursor.execute(
        """
        SELECT COUNT(*) AS total_orders
        FROM orders
        WHERE created_at >= %s
        AND created_at < DATE_ADD(%s, INTERVAL 1 DAY)
        """,
        (start_date, end_date)
    )
    orders = cursor.fetchone()
   
    # Total revenue
    cursor.execute(
        """
        SELECT COALESCE(SUM(total), 0) AS total_revenue
        FROM orders
        WHERE status = 'Delivered'
        AND created_at >= %s
        AND created_at < DATE_ADD(%s, INTERVAL 1 DAY)
        """,
        (start_date, end_date)
    )
    revenue = cursor.fetchone()

    # Completed orders
    cursor.execute(
        """
        SELECT COUNT(*) AS completed_orders
        FROM orders
        WHERE status = 'Delivered'
        AND created_at >= %s
        AND created_at < DATE_ADD(%s, INTERVAL 1 DAY)
        """,
        (start_date, end_date)
    )
    completed = cursor.fetchone()

    # Pending orders
    cursor.execute(
        """
        SELECT COUNT(*) AS pending_orders
        FROM orders
        WHERE status = 'Pending'
        AND created_at >= %s
        AND created_at < DATE_ADD(%s, INTERVAL 1 DAY)
        """,
        (start_date, end_date)
    )
    pending = cursor.fetchone()

        # Best-selling products
    cursor.execute(
        """
        SELECT
            products.name,
            SUM(order_items.quantity) AS total_sold,
            SUM(order_items.quantity * order_items.price) AS product_revenue
        FROM order_items
        JOIN orders ON order_items.order_id = orders.id
        JOIN products ON order_items.product_id = products.id
        WHERE orders.status = 'Delivered'
        AND orders.created_at >= %s
        AND orders.created_at < DATE_ADD(%s, INTERVAL 1 DAY)
        GROUP BY products.id, products.name
        ORDER BY total_sold DESC
        LIMIT 5
        """,
        (start_date, end_date)
    )

    best_selling_products = cursor.fetchall()

    # Monthly sales for the selected date range
    cursor.execute(
        """
        SELECT
            DATE_FORMAT(created_at, '%Y-%m') AS month,
            SUM(total) AS monthly_revenue
        FROM orders
        WHERE status = 'Delivered'
        AND created_at >= %s
        AND created_at < DATE_ADD(%s, INTERVAL 1 DAY)
        GROUP BY DATE_FORMAT(created_at, '%Y-%m')
        ORDER BY month ASC
        """,
        (start_date, end_date)
    )

    monthly_sales = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin_dashboard.html",
        total_products=products["total_products"],
        total_customers=customers["total_customers"],
        total_orders=orders["total_orders"],
        total_revenue=revenue["total_revenue"],
        completed_orders=completed["completed_orders"],
        pending_orders=pending["pending_orders"],
        best_selling_products=best_selling_products,
        monthly_sales=monthly_sales,
        date_filter=date_filter
    )

@app.route('/admin/export-sales')
@admin_required
def export_sales():

    # Get selected date filter
    date_filter = request.args.get("date_filter", "30days")

    today = date.today()

    if date_filter == "today":
        start_date = today

    elif date_filter == "7days":
        start_date = today - timedelta(days=6)

    elif date_filter == "30days":
        start_date = today - timedelta(days=29)

    else:
        date_filter = "30days"
        start_date = today - timedelta(days=29)

    end_date = today

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT
            orders.id AS order_id,
            orders.name AS customer_name,
            orders.total,
            orders.status,
            orders.created_at
        FROM orders
        WHERE orders.status = 'Delivered'
        AND orders.created_at >= %s
        AND orders.created_at < DATE_ADD(%s, INTERVAL 1 DAY)
        ORDER BY orders.created_at DESC
        """,
        (start_date, end_date)
    )

    sales = cursor.fetchall()

    cursor.close()
    connection.close()

    output = io.StringIO()

    writer = csv.writer(output)

    writer.writerow([
        'Order ID',
        'Customer Name',
        'Total (Rs.)',
        'Status',
        'Order Date'
    ])

    for sale in sales:
        writer.writerow([
            sale['order_id'],
            sale['customer_name'],
            sale['total'],
            sale['status'],
            sale['created_at']
        ])

    response = make_response(output.getvalue())

    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = (
        'attachment; filename=stylestore_sales_report.csv'
    )

    return response

@app.route("/admin/products")
@admin_required
def admin_products():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute("SELECT * FROM products ORDER BY id DESC")
    products = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin_products.html",
        products=products
    )

@app.route("/admin/products/add", methods=["GET", "POST"])
@admin_required
def add_product():

    if request.method == "POST":

        name = request.form["name"].strip()
        description = request.form["description"].strip()
        price = request.form["price"]
        category = request.form["category"].strip()
        stock = request.form["stock"]
        image_url = request.form["image_url"].strip()

        if not name or not description or not category:
            flash("Please complete all required fields.", "error")
            return redirect(url_for("add_product"))

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            """
            INSERT INTO products
            (name, description, price, category, stock, image_url)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (name, description, price, category, stock, image_url)
        )

        connection.commit()

        cursor.close()
        connection.close()

        flash("Product added successfully!", "success")
        return redirect(url_for("admin_products"))

    return render_template("add_product.html")

@app.route("/admin/products/edit/<int:product_id>", methods=["GET", "POST"])
@admin_required
def edit_product(product_id):

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    if request.method == "POST":

        name = request.form["name"].strip()
        description = request.form["description"].strip()
        price = request.form["price"]
        category = request.form["category"].strip()
        stock = request.form["stock"]
        image_url = request.form["image_url"].strip()

        try:
            price = Decimal(price)
            stock = int(stock)

            if price <= 0 or stock < 0:
                raise ValueError

            if not name or not description or not category or not image_url:
                raise ValueError

        except (ValueError, Exception):
            cursor.close()
            connection.close()
            flash("Please enter valid product details.", "error")
            return redirect(url_for("edit_product", product_id=product_id))

        cursor.execute(
            """
            UPDATE products
            SET name = %s,
                description = %s,
                price = %s,
                category = %s,
                stock = %s,
                image_url = %s
            WHERE id = %s
            """,
            (name, description, price, category, stock, image_url, product_id)
        )

        connection.commit()
        cursor.close()
        connection.close()

        flash("Product updated successfully!", "success")
        return redirect(url_for("admin_products"))

    cursor.execute(
        "SELECT * FROM products WHERE id = %s",
        (product_id,)
    )

    product = cursor.fetchone()

    cursor.close()
    connection.close()

    if product is None:
        return "Product not found", 404

    return render_template("edit_product.html", product=product)

@app.route("/admin/products/delete/<int:product_id>", methods=["POST"])
@admin_required
def delete_product(product_id):

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        # Check whether product exists in previous orders
        cursor.execute(
            "SELECT COUNT(*) FROM order_items WHERE product_id = %s",
            (product_id,)
        )

        order_count = cursor.fetchone()[0]

        if order_count > 0:
            flash(
                "Cannot delete this product because it exists in order history.",
                "error"
            )
            return redirect(url_for("admin_products"))

        # Delete product
        cursor.execute(
            "DELETE FROM products WHERE id = %s",
            (product_id,)
        )

        if cursor.rowcount == 0:
            flash("Product not found.", "error")
        else:
            connection.commit()
            flash("Product deleted successfully!", "success")

    except Exception:
        connection.rollback()
        flash("Unable to delete product. Please try again.", "error")

    finally:
        cursor.close()
        connection.close()

    return redirect(url_for("admin_products"))
@app.route("/admin/customers")
@admin_required
def admin_customers():

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT id, name, email, created_at
        FROM users
        WHERE role = 'customer'
        ORDER BY created_at DESC
        """
    )

    customers = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin_customers.html",
        customers=customers
    )

@app.route("/admin/orders")
@admin_required
def admin_orders():

    search = request.args.get("search", "").strip()
    status = request.args.get("status", "").strip()

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    query = """
        SELECT
            orders.id,
            orders.name,
            orders.phone,
            orders.city,
            orders.total,
            orders.status,
            orders.created_at,
            users.email
        FROM orders
        JOIN users ON orders.user_id = users.id
        WHERE 1=1
    """

    params = []

    if search:
        query += """
            AND (
                CAST(orders.id AS CHAR) LIKE %s
                OR orders.name LIKE %s
            )
        """

        search_value = f"%{search}%"
        params.extend([search_value, search_value])

    if status:
        query += " AND orders.status = %s"
        params.append(status)

    query += " ORDER BY orders.created_at DESC"

    cursor.execute(query, tuple(params))

    orders = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin_orders.html",
        orders=orders,
        search=search,
        selected_status=status
    )

@app.route("/admin/orders/<int:order_id>")
@admin_required
def admin_order_details(order_id):

    connection = get_db_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT *
        FROM orders
        WHERE id = %s
        """,
        (order_id,)
    )

    order = cursor.fetchone()

    if not order:
        cursor.close()
        connection.close()
        flash("Order not found.", "error")
        return redirect(url_for("admin_orders"))

    cursor.execute(
        """
        SELECT
            order_items.quantity,
            order_items.price,
            products.name
        FROM order_items
        JOIN products ON order_items.product_id = products.id
        WHERE order_items.order_id = %s
        """,
        (order_id,)
    )

    items = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "admin_order_details.html",
        order=order,
        items=items
    )

@app.route("/admin/orders/update-status/<int:order_id>", methods=["POST"])
@admin_required
def update_order_status(order_id):

    new_status = request.form.get("status")

    allowed_statuses = [
        "Pending",
        "Processing",
        "Shipped",
        "Delivered",
        "Cancelled"
    ]

    if new_status not in allowed_statuses:
        flash("Invalid order status.", "error")
        return redirect(url_for("admin_order_details", order_id=order_id))

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute(
        """
        UPDATE orders
        SET status = %s
        WHERE id = %s
        """,
        (new_status, order_id)
    )

    connection.commit()

    cursor.close()
    connection.close()

    flash("Order status updated successfully!", "success")

    return redirect(url_for("admin_order_details", order_id=order_id))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
