.PHONY: all data synthetic db marts queries charts dashboard models app api powerbi pbip validate test clean

all: data db marts queries models dashboard powerbi

data:
	python3 -m src.ingestion.download_data

synthetic:
	python3 -m src.ingestion.generate_synthetic

db: data
	python3 -m src.transformation.load_postgres

marts:
	python3 -m src.transformation.build_marts

queries:
	python3 -m src.analytics.run_sql_library

charts:
	python3 -m src.visualization.make_charts

dashboard:
	python3 -m dashboards.build_dashboard

models:
	python3 -m src.machine_learning.train_delivery_risk
	python3 -m src.machine_learning.churn_prediction
	python3 -m src.machine_learning.customer_segmentation
	python3 -m src.machine_learning.clv_estimation
	python3 -m src.forecasting.sales_forecasting
	python3 -m src.forecasting.demand_forecasting

app:
	python3 -m streamlit run application/frontend/app.py

api:
	python3 -m uvicorn application.api.main:app --port 8000

powerbi:
	python3 -m src.visualization.export_powerbi

pbip:
	python3 powerbi/build_pbip.py

validate:
	python3 -m src.validation.reconcile_metrics
	python3 -m src.validation.check_leakage
	python3 -m src.validation.run_notebooks

test:
	python3 -m unittest discover -s tests -v

clean:
	rm -rf data/processed/pgdata data/processed/query_results data/processed/powerbi
