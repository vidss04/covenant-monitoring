.PHONY: data test eval demo app prototype demo-site demo-claude record-claude report all
data:
	python -m datagen.generate
test:
	python -m pytest -q
eval:
	python -m eval.run_eval
demo:
	python demo.py
app:
	streamlit run app/approval_app.py
prototype:
	streamlit run app/prototype.py
demo-site:
	streamlit run app/demo_app.py
demo-claude:
	python -m app.claude_run
record-claude:
	python -m app.record_claude_runs
all: data test eval
report:
	cd report && npm install --silent && node build_report.js
