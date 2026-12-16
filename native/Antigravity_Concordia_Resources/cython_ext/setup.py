import os
from setuptools import setup, Extension
from Cython.Build import cythonize

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RUST_LIB = os.path.join(ROOT, "rust_core", "target", "release")
ext = Extension(
    "concordia_cy", sources=["concordia_cy.pyx"],
    include_dirs=[os.path.join(ROOT, "c_core")],
    library_dirs=[RUST_LIB], libraries=["concordia_rs"],
    extra_link_args=[f"-Wl,-rpath,{RUST_LIB}"],
)
setup(name="concordia_cy", ext_modules=cythonize([ext], compiler_directives={"language_level": "3"}))
