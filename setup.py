from setuptools import setup, find_packages

setup(
    name="tfswitch",
    version="1.0.0",
    packages=find_packages(),
    install_requires=[
        "requests",
        "InquirerPy",
        "packaging",
    ],
    entry_points={
        "console_scripts": [
            "tfswitch=tfswitch.cli:main",
        ],
    },
    python_requires=">=3.7",
)
