from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash
from lxml import etree
import xml.etree.ElementTree as ET
import io
import os
import base64
import requests
import uuid
import threading
import time
import sqlite3

app = Flask(__name__)
app.config['SECRET_KEY'] = 'HAWilD9Qe0VFJzIEuzR93X90Hs'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///site.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SESSION_COOKIE_HTTPONLY'] = True

flag = os.getenv("FLAG")

db = SQLAlchemy(app)

def clear_all_news():
    db_path = 'instance/site.db'
    
    if not os.path.exists(db_path):
        print(f"Database not found: {db_path}")
        return
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    count = cursor.execute("SELECT COUNT(*) FROM news_item").fetchone()[0]
    
    if count == 0:
        print("No news to delete")
    else:
        cursor.execute("DELETE FROM news_item")
        cursor.execute("DELETE FROM rss_feed")
        conn.commit()
        print(f"{count} news deleted")
    
    conn.close()

def clear_news_scheduler():
    while True:
        time.sleep(600)
        try:
            clear_all_news()
        except Exception as e:
            print(f"Error clearing news: {e}")


news_clear_thread = threading.Thread(target=clear_news_scheduler, daemon=True)
news_clear_thread.start()

# models
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(150), nullable=False)
    rss_feeds = db.relationship('RSSFeed', backref='user', lazy=True)

class RSSFeed(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    url = db.Column(db.String(500), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

class NewsItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)

# create db
with app.app_context():
    db.create_all()

# create db and admin user on startup
with app.app_context():
    db.create_all()
    # check and create admin user if not exists
    admin_user = User.query.filter_by(id=1).first()
    if not admin_user:
        admin_user = User(id=1, username="admin", password=generate_password_hash("rV2ft15TSC0UzkLq6ifZ"))
        db.session.add(admin_user)
        db.session.commit()

# routes
@app.route('/')
def home():
    return render_template('home.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = generate_password_hash(request.form['password'])
        user = User(username=username, password=password)
        db.session.add(user)
        try:
            db.session.commit()
            flash('Registration successful! Please log in.', 'success')
            return redirect(url_for('login'))
        except IntegrityError:
            db.session.rollback()
            flash('Username already exists. Please choose another one.', 'error')
            return redirect(url_for('register'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        user = User.query.filter_by(username=request.form['username']).first()
        if user and check_password_hash(user.password, request.form['password']):
            session['user_id'] = user.id
            session['username'] = user.username
            session['session_id'] = str(uuid.uuid4())
            return redirect(url_for('profile'))
        flash('Invalid credentials')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))

@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    if request.method == 'POST':
        rss_url = request.form['rss_url']
        if not rss_url.startswith(('http://', 'https://')):
            flash('Invalid RSS URL. Must start with http:// or https://.')
            return redirect(url_for('profile'))
        new_feed = RSSFeed(url=rss_url, user_id=user.id)
        db.session.add(new_feed)
        db.session.commit()
        try:
            import_rss(rss_url, user.id)
            flash('RSS feed added and content imported!')
            return redirect(url_for('news'))
        except Exception as e:
            flash(f'Error importing RSS feed: {str(e)}')
    feeds = RSSFeed.query.filter_by(user_id=user.id).all()
    session_cookie = request.cookies.get(app.config['SESSION_COOKIE_NAME'], 'N/A')
    return render_template('profile.html', username=session['username'], feeds=feeds, session_id=session_cookie)

def import_rss(url, user_id):
    try:
        response = requests.get(url, timeout=5)
        response.raise_for_status()
        # parse with lxml, disabling external entities
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        etree.parse(io.BytesIO(response.content), parser)
        # parse with feedparser for RSS content
        source = ET.fromstring(response.content)
        for item in source.findall(".//item"):
            title = item.findtext("title")
            content = item.findtext("description")
            # store raw content
            new_item = NewsItem(title=title, content=content, user_id=user_id)
            db.session.add(new_item)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        raise Exception(f"Failed to import RSS: {str(e)}")

@app.route('/news')
def news():
    items = NewsItem.query.order_by(NewsItem.id.desc()).limit(10).all()
    return render_template('news.html', items=items)

@app.route('/support')
def support():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = User.query.get(session['user_id'])
    session_cookie = request.cookies.get(app.config['SESSION_COOKIE_NAME'], 'N/A')
    # cookie to support token
    support_token = base64.b64encode(session_cookie.encode()).decode()
    return render_template('support.html', user_id=user.id, username=user.username, support_token=support_token)

@app.route('/admin')
def admin():
    if 'user_id' not in session or session['user_id'] != 1:
        return "Access Denied", 403
    return render_template('admin.html', flag=flag)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)
