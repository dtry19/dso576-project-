"""Execute Jamie's unchanged notebook from the repository root."""
from pathlib import Path
import hashlib
import nbformat
from nbclient import NotebookClient

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    notebook = root / 'notebooks/Jamie Data Cleaning.ipynb'
    raw = root / 'dataset/Appliances_sample.jsonl'
    before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (notebook, raw)]
    nb = nbformat.read(notebook, as_version=4)
    NotebookClient(nb, timeout=600, kernel_name='python3', resources={'metadata': {'path': str(root)}}).execute()
    assert before == [hashlib.sha256(p.read_bytes()).hexdigest() for p in (notebook, raw)]
    print('Executed Jamie notebook; notebook and raw source SHA-256 checksums unchanged.')
    print('Generated output/Appliances_cleaned.jsonl and output/Appliances_cleaned_50_examples.jsonl')
