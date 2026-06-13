from flask import Flask, render_template, session, request, redirect, url_for
import pandas as pd
import json
from datetime import date
from models.cart import Cart

# --- Configuration pour Matplotlib (sans interface graphique) ---
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

app = Flask(__name__)
app.secret_key = "ecommerce-secret-key-2024"

# ---------- FONCTIONS STATISTIQUES ----------
def load_stats():
    try:
        with open("data/stats.json", "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        default_stats = {"visits": 0, "purchases": 0, "daily_visits": {}, "daily_purchases": {}}
        save_stats(default_stats)
        return default_stats

def save_stats(stats):
    with open("data/stats.json", "w") as f:
        json.dump(stats, f, indent=2)

def add_visit():
    stats = load_stats()
    stats["visits"] += 1
    today = str(date.today())
    stats["daily_visits"][today] = stats["daily_visits"].get(today, 0) + 1
    save_stats(stats)

def add_purchase():
    stats = load_stats()
    stats["purchases"] += 1
    today = str(date.today())
    stats["daily_purchases"][today] = stats["daily_purchases"].get(today, 0) + 1
    save_stats(stats)

# Middleware : compte chaque visite (sauf fichiers statiques et page stats)
@app.before_request
def before_request():
    if not request.path.startswith('/static') and request.endpoint != 'stats':
        add_visit()

# ---------- GÉNÉRATION DES GRAPHIQUES AVEC MATPLOTLIB, PANDAS, NUMPY ----------
def generate_stats_charts():
    stats = load_stats()
    days = list(stats["daily_visits"].keys())
    visits = list(stats["daily_visits"].values())
    purchases = [stats["daily_purchases"].get(d, 0) for d in days]

    # Conversion en DataFrame Pandas
    df = pd.DataFrame({
        'date': pd.to_datetime(days),
        'visits': visits,
        'purchases': purchases
    }).sort_values('date')

    # S'assurer que le dossier static/charts existe
    import os
    os.makedirs('static/charts', exist_ok=True)

    # 1. Column chart (histogramme) : visites par jour
    plt.figure(figsize=(8, 4))
    plt.bar(df['date'].dt.strftime('%Y-%m-%d'), df['visits'], color='#3498db')
    plt.title('Visites par jour')
    plt.xlabel('Date')
    plt.ylabel('Nombre de visites')
    plt.xticks(rotation=45, ha='right')
    plt.tight_layout()
    plt.savefig('static/charts/column_chart.png')
    plt.close()

    # 2. Scatter plot : relation visites vs achats + droite de régression (NumPy)
    plt.figure(figsize=(6, 6))
    plt.scatter(df['visits'], df['purchases'], c='#e67e22', s=100, alpha=0.7, label='Données')
    if len(df) > 1:
        z = np.polyfit(df['visits'], df['purchases'], 1)
        p = np.poly1d(z)
        plt.plot(df['visits'], p(df['visits']), "r--", alpha=0.5, label='Tendance')
    plt.title('Relation visites / achats')
    plt.xlabel('Visites (par jour)')
    plt.ylabel('Achats (par jour)')
    plt.grid(True)
    plt.legend()
    plt.tight_layout()
    plt.savefig('static/charts/scatter_plot.png')
    plt.close()

    # 3. Pie chart : répartition des achats (seulement jours avec achats > 0)
    df_achats = df[df['purchases'] > 0].copy()
    if not df_achats.empty:
        plt.figure(figsize=(6, 6))
        plt.pie(df_achats['purchases'],
                labels=df_achats['date'].dt.strftime('%Y-%m-%d'),
                autopct='%1.1f%%',
                startangle=90)
        plt.title('Répartition des achats par jour')
        plt.tight_layout()
        plt.savefig('static/charts/pie_chart.png')
    else:
        plt.figure(figsize=(6, 6))
        plt.text(0.5, 0.5, 'Aucun achat enregistré', ha='center', va='center', fontsize=14)
        plt.axis('off')
        plt.savefig('static/charts/pie_chart.png')
    plt.close()

# ---------- FONCTIONS PRODUITS (Pandas) ----------
def get_all_products():
    df = pd.read_csv("data/products.csv")
    products = []
    for idx, row in df.iterrows():
        products.append({"id": idx, "name": row["name"], "price": float(row["price"])})
    return products

def get_product_by_id(product_id):
    for p in get_all_products():
        if p["id"] == product_id:
            return p
    return None

# ---------- PANIER (SESSION) ----------
def get_cart():
    cart = Cart()
    cart_data = session.get('cart_data', [])
    for item in cart_data:
        product = get_product_by_id(item['product_id'])
        if product:
            from models.product import Product
            p = Product(product["id"], product["name"], product["price"])
            cart.add_product(p, item['quantity'])
    return cart

def save_cart(cart):
    cart_data = []
    for product, quantity in cart.get_items():
        cart_data.append({'product_id': product.id, 'quantity': quantity})
    session['cart_data'] = cart_data

# ---------- ROUTES ----------
@app.route("/")
def home():
    cart = get_cart()
    products = get_all_products()
    return render_template("index.html", products=products, cart=cart)

@app.route("/add-to-cart/<int:product_id>")
def add_to_cart(product_id):
    cart = get_cart()
    product = get_product_by_id(product_id)
    if product:
        from models.product import Product
        p = Product(product["id"], product["name"], product["price"])
        cart.add_product(p, 1)
        save_cart(cart)
    return redirect(url_for('home'))

@app.route("/cart")
def view_cart():
    cart = get_cart()
    return render_template("cart.html", cart=cart)

@app.route("/update-cart", methods=["POST"])
def update_cart():
    cart = get_cart()
    product_id = int(request.form["product_id"])
    quantity = int(request.form["quantity"])
    cart.update_quantity(product_id, quantity)
    save_cart(cart)
    return redirect(url_for('view_cart'))

@app.route("/remove-from-cart/<int:product_id>")
def remove_from_cart(product_id):
    cart = get_cart()
    cart.remove_product(product_id)
    save_cart(cart)
    return redirect(url_for('view_cart'))

@app.route("/clear-cart")
def clear_cart():
    cart = get_cart()
    cart.clear()
    save_cart(cart)
    return redirect(url_for('view_cart'))

@app.route("/search")
def search():
    cart = get_cart()
    query = request.args.get("q", "").lower()
    products = [p for p in get_all_products() if query in p["name"].lower()]
    return render_template("index.html", products=products, cart=cart, search_query=query)

@app.route("/checkout")
def checkout():
    cart = get_cart()
    add_purchase()  # Compte la commande

    message = " Electro Hajar - Nouvelle commande%0A%0A"
    message += "Détails :%0A"
    for product, quantity in cart.get_items():
        message += f"• {product.name} : {quantity} x {product.price} DH = {product.price * quantity} DH%0A"
    message += f"%0ATotal : {cart.total()} DH%0A"
    message += "%0AMerci de confirmer votre commande."

    whatsapp_url = f"https://wa.me/212612067478?text={message}"
    return redirect(whatsapp_url)

@app.route("/stats")
def stats():
    # Génère les graphiques à jour (avec pandas, numpy, matplotlib)
    generate_stats_charts()
    
    stats_data = load_stats()
    total_visits = stats_data["visits"]
    total_purchases = stats_data["purchases"]
    conversion = (total_purchases / total_visits * 100) if total_visits > 0 else 0

    return render_template("stats.html",
                         total_visits=total_visits,
                         total_purchases=total_purchases,
                         conversion=round(conversion, 1))

if __name__ == "__main__":
    app.run(debug=True)