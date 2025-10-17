# Backend (Django)

Requirements: Python 3.10+, virtualenv

Setup

1. Create and activate venv

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2. Copy `.env.example` to `.env` and set DATABASE_URL and Cloudinary credentials.

3. Run migrations and start server:

```powershell
python manage.py migrate
python manage.py runserver
```

Notes
- Uses JWT auth endpoints at `/api/auth/token/`.
- Uploads use Cloudinary (configure env vars).
