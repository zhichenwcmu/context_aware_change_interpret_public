# Context-Aware Instance-Level Change Interpretation from BIM to BEM

Supplementary code and data for:

> Wang et al. Context-Aware Instance-Level Change Interpretation from BIM to BEM

This repository contains the executable Python scripts, examples.

---

## Repository Structure

```
Change-Interpretation/
├── README.md
├── requirements.txt
├── example*/
├── main.ipynb
├── ifcdiff.py
├── utils.py
├── KG_Generation.c
```

---

## Data

All examples are from Porter Hall Revit Model


## Scripts

Each script corresponds to a workflow stage described in the paper:

| Script | Description |
|--------|-------------|
| `KG_Generation.c` | Construct heat transfer knowledge graphs |
| `ifcdiff.py` | Change detection and BIM change enrichment |
| `utils.py` | BIM change enrichment and change interpretation|

---

## Environment Setup

Python 3.13 was used during the study.

```bash
# 1. (Optional but recommended) create a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt
```

---

## Running the Scripts

Run main.ipynb


## License

Code: MIT License  
Data: derived from Autodesk's publicly available Snowdon Towers sample
project and shared for research reproducibility under fair use.

---

## Citation

If you use this code or data in your research, please cite the paper above.
