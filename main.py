import json
from pathlib import Path
from fastapi import FastAPI, Request, Depends, Cookie
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from database import engine, get_db, Base
import models

Base.metadata.create_all(bind=engine)

app = FastAPI()
app.mount('/static', StaticFiles(directory='static'), name='static')
templates = Jinja2Templates(directory='templates')

def load_games():
    with open('data/games.json', encoding='utf-8') as f:
        return json.load(f)

def get_current_user(session_user: str = Cookie(default=None)):
    return session_user   # просто имя пользователя в cookie

@app.get('/', response_class=HTMLResponse)
async def index(request: Request, user=Depends(get_current_user)):
    games = load_games()
    return templates.TemplateResponse(
        request=request,
        name='index.html',
        context={'games': games, 'user': user}
    )

from fastapi import Form
from fastapi.responses import RedirectResponse
from auth import hash_password, verify_password

@app.get('/register', response_class=HTMLResponse)
async def register_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name='register.html',
        context={'error': None}
    )

@app.post('/register')
async def register(request: Request, db: Session = Depends(get_db),
                   username: str = Form(...), password: str = Form(...)):
    existing = db.query(models.User).filter_by(username=username).first()
    if existing:
        return templates.TemplateResponse(
            request=request,
            name='register.html',
            context={'error': 'Пользователь уже существует'}
        )
    user = models.User(username=username, password=hash_password(password))
    db.add(user)
    db.commit()
    return RedirectResponse('/login', status_code=302)


@app.get('/login', response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name='login.html',
        context={'error': None}
    )

@app.post('/login')
async def login(request: Request, db: Session = Depends(get_db),
                username: str = Form(...), password: str = Form(...)):
    user = db.query(models.User).filter_by(username=username).first()
    if not user or not verify_password(password, user.password):
        return templates.TemplateResponse(
            request=request,
            name='login.html',
            context={'error': 'Неверный логин или пароль'}
        )
    response = RedirectResponse('/', status_code=302)
    response.set_cookie('session_user', username)
    return response

@app.get('/logout')
async def logout():
    response = RedirectResponse('/', status_code=302)
    response.delete_cookie('session_user')
    return response

@app.get('/cart', response_class=HTMLResponse)
async def cart(request: Request, db: Session = Depends(get_db),
               user=Depends(get_current_user)):
    if not user:
        return RedirectResponse('/login', status_code=302)
    db_user = db.query(models.User).filter_by(username=user).first()
    items = db.query(models.CartItem).filter_by(user_id=db_user.id).all()
    games = load_games()
    games_map = {g['id']: g for g in games}
    cart_games = [games_map[i.game_id] for i in items if i.game_id in games_map]
    total = sum(g['price'] for g in cart_games)
    return templates.TemplateResponse(
        request=request,
        name='cart.html',
        context={'cart_games': cart_games, 'total': total, 'user': user}
    )

@app.post('/cart/add')
async def cart_add(db: Session = Depends(get_db),
                   user=Depends(get_current_user),
                   game_id: int = Form(...)):
    if not user:
        return RedirectResponse('/login', status_code=302)
    db_user = db.query(models.User).filter_by(username=user).first()
    exists = db.query(models.CartItem).filter_by(
        user_id=db_user.id, game_id=game_id).first()
    if not exists:
        db.add(models.CartItem(user_id=db_user.id, game_id=game_id))
        db.commit()
    return RedirectResponse('/', status_code=302)

@app.post('/cart/remove')
async def cart_remove(db: Session = Depends(get_db),
                      user=Depends(get_current_user),
                      game_id: int = Form(...)):
    db_user = db.query(models.User).filter_by(username=user).first()
    db.query(models.CartItem).filter_by(
        user_id=db_user.id, game_id=game_id).delete()
    db.commit()
    return RedirectResponse('/cart', status_code=302)