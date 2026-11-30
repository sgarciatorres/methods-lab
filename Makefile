# make env   set up Python and R dependencies
# make all   run both demos and rebuild the pages
# make mc    rerun the size and power check (~30 min)

.PHONY: all env hte rare mc pages

all: hte rare pages

env:
	python3 -m venv .venv
	.venv/bin/pip install -r requirements.txt
	Rscript install.R

hte:
	Rscript code/ensemble_hte_demo.R

rare:
	.venv/bin/python code/imbalanced_prediction_demo.py

mc:
	Rscript code/mc_size_check.R

pages:
	python3 docs/build.py
