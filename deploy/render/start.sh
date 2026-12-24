set -eu
: "${PREVIEW_PASSWORD:?Missing preview password}" "${SECRET_KEY:?Missing API key}" "${RENDER_EXTERNAL_URL:?Missing Render origin}" "${DATABASE_URL:?Missing preview database}"
export FRONTEND_ORIGIN="$RENDER_EXTERNAL_URL"
# SQLAlchemy 2.1 maps postgresql:// to psycopg 3, but requirements.txt installs psycopg2.
export DATABASE_URL="postgresql+psycopg2://${DATABASE_URL#*://}"
python -c 'import os; from sqlalchemy.engine import make_url; u=make_url(os.environ["DATABASE_URL"]); exit(0 if u.get_backend_name()=="postgresql" and u.database=="melodix_preview" and len(os.environ["PREVIEW_PASSWORD"])>=32 else "Expected the dedicated preview database and generated password")'
python -m alembic upgrade head
python -m app.db.seed_section_one
python -m app.db.seed_notes
exec python -m uvicorn preview:create_preview --factory --ws none --host 0.0.0.0 --port "${PORT:-10000}"
