run-back:
	uvicorn app.main:app

run-front:
	cd frontend && npm run dev