
import os
from dotenv import load_dotenv
from decimal import Decimal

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

# Load environment variables
load_dotenv()

app = Flask(__name__)

# Configure Flask session security
app.secret_key = os.environ["FLASK_SECRET_KEY"]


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
            flash("Please enter valid details. Password must be at least 8 characters.")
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
                flash("This email is already registered.")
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

            flash("Registration successful! Your account has been created.")
            return redirect(url_for("home"))

        except Exception:
            if connection:
                connection.rollback()

            flash("Registration failed. Please try again.")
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

                flash("Login successful! Welcome back.")
                return redirect(url_for("home"))

            flash("Invalid email or password.")
            return redirect(url_for("login"))

        except Exception:
            flash("Login failed. Please try again.")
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

    flash("You have been logged out successfully.")

    return redirect(url_for("home"))



if __name__ == "__main__":
    app.run(debug=True)
