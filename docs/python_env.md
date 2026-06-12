# How to install python environment for this project

I recommend to use `uv` to create virtual environment and install dependencies.
If you don't have `uv` installed, you can install it using pip

```bash
pip install uv
```

Then create virtual environment using below command
```bash
uv venv
```

Above will create a virtual environment named `.venv` within current directory.

Next you run below to install all dependencies specified in ```pyproject.toml```

```bash
uv pip install --trusted-host pnv-it-lreg0001.mgmt.corporate.org --find-links ./py_wheels/ -e .
```

To install with dev dependencies

```bash
uv pip install --trusted-host pnv-it-lreg0001.mgmt.corporate.org --find-links ./py_wheels/ -e ".[dev]"
```