from setuptools import setup, find_packages

setup(
    name="stratum-cli",
    version="0.1.0",
    packages=find_packages(),
    include_package_data=True,
    install_requires=[
        "click>=8.0",
        "kuzu>=0.11.0",
        "faiss-cpu>=1.7.0",
        "numpy>=1.24.0",
        "onnxruntime>=1.15.0",
        "transformers>=4.30.0",
        "sentencepiece>=0.1.99",
        "GitPython>=3.1.0",
        "pathspec>=0.11.0",
        "watchdog>=3.0.0",
        "mcp>=1.0.0",
    ],
    entry_points={
        "console_scripts": [
            "stratum=cli.main:cli",
        ],
    },
    python_requires=">=3.10",
    description="Stratum — Layered graph pipeline engine with vector embeddings",
    url="https://github.com/AlotfyDev/Stratum",
)
