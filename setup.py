"""Setup script for dvc-pipeline-repro."""

from setuptools import setup, find_packages

setup(
    name="dvc-pipeline-repro",
    version="0.1.0",
    description="Reproduce DVC pipelines by executing stages in dependency order with change detection",
    author="leeroopedia",
    python_requires=">=3.10",
    packages=find_packages(where="src", include=["*"]),
    package_dir={"": "src"},
    install_requires=[
        "networkx>=3.0",
        "pyyaml>=6.0",
        "funcy>=2.0",
    ],
    entry_points={
        "console_scripts": [
            "dvc-repro=scripts.reproduce:main",
        ],
    },
)
