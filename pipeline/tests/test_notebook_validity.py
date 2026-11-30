from pathlib import Path
import nbformat


def test_colab_notebook_is_valid_nbformat():
    nb_path = Path(__file__).resolve().parents[2] / "colab" / "TegakiAI_Font_Generator.ipynb"
    assert nb_path.exists()
    nb = nbformat.read(nb_path, as_version=4)
    nbformat.validate(nb)
    code_cells = [c for c in nb.cells if c.cell_type == "code"]
    assert len(code_cells) >= 5
