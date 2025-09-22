from fastapi import FastAPI, Request, Depends, HTTPException, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from typing import List
import models
from database import engine, get_db
from auth import (
    authenticate_user,
    create_access_token,
    verify_token,
    get_password_hash,
    verify_password,
)
from datetime import timedelta
import uvicorn

# Create database tables
models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Notes Manager")

# Mount static files and templates
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")


# Dependency to get current user from token
def get_current_user(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get("access_token")
    if not token:
        return None

    payload = verify_token(token)
    if not payload:
        return None

    username = payload.get("sub")
    user = db.query(models.User).filter(models.User.username == username).first()
    return user


# Routes
@app.get("/", response_class=HTMLResponse)
async def root(request: Request, current_user: models.User = Depends(get_current_user)):
    if not current_user:
        return RedirectResponse(url="/login")
    return RedirectResponse(url="/notes")


@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request})


@app.post("/register")
async def register(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    # Check if user already exists
    existing_user = (
        db.query(models.User).filter(models.User.username == username).first()
    )
    if existing_user:
        return templates.TemplateResponse(
            "register.html", {"request": request, "error": "Username already exists"}
        )

    # Create new user
    hashed_password = get_password_hash(password)
    new_user = models.User(username=username, hashed_password=hashed_password)
    db.add(new_user)
    db.commit()

    return templates.TemplateResponse(
        "register.html",
        {"request": request, "message": "Registration successful! Please login."},
    )


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})


@app.post("/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = authenticate_user(db, username, password)
    if not user:
        return templates.TemplateResponse(
            "login.html", {"request": request, "error": "Invalid credentials"}
        )

    # Create token
    access_token = create_access_token(
        data={"sub": user.username},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )

    response = RedirectResponse(url="/notes", status_code=303)
    response.set_cookie(key="access_token", value=access_token, httponly=True)
    return response


@app.get("/notes", response_class=HTMLResponse)
async def notes_page(
    request: Request,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user:
        return RedirectResponse(url="/login")

    # Get user's notes
    notes = db.query(models.Note).filter(models.Note.user_id == current_user.id).all()

    return templates.TemplateResponse(
        "notes.html", {"request": request, "user": current_user, "notes": notes}
    )


@app.post("/notes")
async def create_note(
    request: Request,
    title: str = Form(...),
    content: str = Form(...),
    is_public: bool = Form(False),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user:
        return RedirectResponse(url="/login")

    new_note = models.Note(
        title=title, content=content, is_public=is_public, user_id=current_user.id
    )
    db.add(new_note)
    db.commit()

    return RedirectResponse(url="/notes", status_code=303)


@app.get("/notes/{note_id}/edit", response_class=HTMLResponse)
async def edit_note_page(
    request: Request,
    note_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user:
        return RedirectResponse(url="/login")

    note = (
        db.query(models.Note)
        .filter(models.Note.id == note_id, models.Note.user_id == current_user.id)
        .first()
    )

    if not note:
        raise HTTPException(status_code=404, detail="Note not found")

    return templates.TemplateResponse(
        "edit_note.html", {"request": request, "note": note}
    )


@app.post("/notes/{note_id}/edit")
async def update_note(
    request: Request,
    note_id: int,
    title: str = Form(...),
    content: str = Form(...),
    is_public: bool = Form(False),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user:
        return RedirectResponse(url="/login")

    note = (
        db.query(models.Note)
        .filter(models.Note.id == note_id, models.Note.user_id == current_user.id)
        .first()
    )

    if not note:
        raise HTTPException(status_code=404, detail="Note not found")

    note.title = title
    note.content = content
    note.is_public = is_public
    db.commit()

    return RedirectResponse(url="/notes", status_code=303)


@app.post("/notes/{note_id}/delete")
async def delete_note(
    note_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user:
        return RedirectResponse(url="/login")

    note = (
        db.query(models.Note)
        .filter(models.Note.id == note_id, models.Note.user_id == current_user.id)
        .first()
    )

    if note:
        db.delete(note)
        db.commit()

    return RedirectResponse(url="/notes", status_code=303)


@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/login")
    response.delete_cookie("access_token")
    return response


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
