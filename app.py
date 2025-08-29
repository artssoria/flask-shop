from flask import Flask, render_template, redirect, url_for, request, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, login_required, logout_user, current_user, UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os


# --- Configuración de la app ---
app = Flask(__name__)
app.config['SECRET_KEY'] = 'clave-secreta'  # cámbiala en producción
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///compras.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

login_manager = LoginManager(app)
login_manager.login_view = 'login'

# --- Modelos ---
class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)

class Ticket(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    negocio = db.Column(db.String(120), nullable=False)
    fecha = db.Column(db.DateTime, default=datetime.utcnow)
    total = db.Column(db.Float, default=0)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    compras = db.relationship('Compra', backref='ticket', cascade="all, delete-orphan")

class Compra(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    producto = db.Column(db.String(100), nullable=False)
    cantidad = db.Column(db.Integer, nullable=False)
    precio = db.Column(db.Float, nullable=False)
    subtotal = db.Column(db.Float, nullable=False)
    ticket_id = db.Column(db.Integer, db.ForeignKey('ticket.id'), nullable=False)

# --- Cargar usuario para login ---
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# --- Rutas ---
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/compras')
@login_required
def compras():
    # Busca el ticket actual (sin finalizar) o crea uno nuevo
    ticket = Ticket.query.filter_by(user_id=current_user.id).order_by(Ticket.fecha.desc()).first()
    if not ticket:
        ticket = Ticket(negocio='', user_id=current_user.id)
        db.session.add(ticket)
        db.session.commit()
    compras = ticket.compras
    total = sum(c.subtotal for c in compras)
    ticket.total = total
    db.session.commit()
    # Historial: tickets anteriores (excluyendo el actual si está vacío)
    historial = Ticket.query.filter(Ticket.user_id==current_user.id, Ticket.id!=ticket.id).order_by(Ticket.fecha.desc()).all()
    return render_template('compras.html', compras=compras, total=total, ticket=ticket, historial=historial)

@app.route('/nueva_compra', methods=['POST'])
@login_required
def nueva_compra():
    data = request.get_json()
    producto = data['producto']
    cantidad = int(data['cantidad'])
    precio = float(data['precio'])
    subtotal = cantidad * precio
    ticket_id = int(data['ticket_id'])
    compra = Compra(producto=producto, cantidad=cantidad, precio=precio, subtotal=subtotal, ticket_id=ticket_id)
    db.session.add(compra)
    db.session.commit()
    # Actualiza el total del ticket
    ticket = Ticket.query.get(ticket_id)
    ticket.total = sum(c.subtotal for c in ticket.compras)
    db.session.commit()
    return jsonify({
        "id": compra.id,
        "producto": compra.producto,
        "cantidad": compra.cantidad,
        "precio": compra.precio,
        "subtotal": compra.subtotal
    })

@app.route('/finalizar_ticket', methods=['POST'])
@login_required
def finalizar_ticket():
    ticket_id = int(request.form['ticket_id'])
    ticket = Ticket.query.get(ticket_id)
    ticket.fecha = datetime.utcnow()
    db.session.commit()
    # Crea un nuevo ticket vacío para la siguiente compra
    nuevo_ticket = Ticket(negocio='', user_id=current_user.id)
    db.session.add(nuevo_ticket)
    db.session.commit()
    flash("Compra finalizada y guardada en el historial.", "success")
    return redirect(url_for('compras'))

@app.route('/actualizar_negocio', methods=['POST'])
@login_required
def actualizar_negocio():
    data = request.get_json()
    ticket_id = int(data['ticket_id'])
    negocio = data['negocio']
    ticket = Ticket.query.get(ticket_id)
    ticket.negocio = negocio
    db.session.commit()
    return jsonify({"success": True})

@app.route('/eliminar_compra/<int:compra_id>', methods=['DELETE'])
@login_required
def eliminar_compra(compra_id):
    compra = Compra.query.get_or_404(compra_id)
    ticket = Ticket.query.get(compra.ticket_id)
    db.session.delete(compra)
    db.session.commit()
    # Actualiza el total del ticket
    ticket.total = sum(c.subtotal for c in ticket.compras)
    db.session.commit()
    return {"success": True}

@app.route('/editar_compra/<int:compra_id>', methods=['PUT'])
@login_required
def editar_compra(compra_id):
    compra = Compra.query.get_or_404(compra_id)
    data = request.get_json()
    compra.producto = data['producto']
    compra.cantidad = int(data['cantidad'])
    compra.precio = float(data['precio'])
    compra.subtotal = compra.cantidad * compra.precio
    db.session.commit()
    # Actualiza el total del ticket
    ticket = Ticket.query.get(compra.ticket_id)
    ticket.total = sum(c.subtotal for c in ticket.compras)
    db.session.commit()
    return {
        "success": True,
        "compra": {
            "producto": compra.producto,
            "cantidad": compra.cantidad,
            "precio": compra.precio,
            "subtotal": compra.subtotal
        }
    }

@app.route('/historial')
@login_required
def historial():
    historial = Ticket.query.filter(Ticket.user_id==current_user.id, Ticket.total>0).order_by(Ticket.fecha.desc()).all()
    return render_template('historial.html', historial=historial)

@app.route('/login', methods=['GET', 'POST'])
def login():
    # Aquí va tu lógica de login
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        if User.query.filter_by(username=username).first():
            flash('El usuario ya existe', 'danger')
        else:
            user = User(username=username, password=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            flash('Usuario registrado correctamente', 'success')
            return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/productos')
@login_required
def productos():
    historial = Ticket.query.filter(Ticket.user_id == current_user.id, Ticket.total > 0).order_by(Ticket.fecha.desc()).all()
    return render_template('productos.html', historial=historial)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/detalle_compra/<int:ticket_id>')
@login_required
def detalle_compra(ticket_id):
    ticket = Ticket.query.get_or_404(ticket_id)
    return render_template('detalle_compra.html', ticket=ticket)

# --- Crear la BD ---
with app.app_context():
    db.create_all()

# --- Run local ---
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)
