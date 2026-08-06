# setup_A.py

from pathlib import Path

from Cython.Build import cythonize
from setuptools import Extension, setup


project_directory = Path(__file__).parent

extensions = [
    Extension(
        name="KG_Generation",
        sources=[str(project_directory / "KG_Generation.py")],
    )
]

setup(
    name="protected_KG_Generation",
    version="1.0.0",
    ext_modules=cythonize(
        extensions,
        compiler_directives={
            "language_level": "3",
            "embedsignature": False,
        },
    ),
)