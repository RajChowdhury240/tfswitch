from pathlib import Path

from setuptools import find_packages, setup

setup(
    name="tfswitch",
    version="1.2.0",
    description="Interactive Terraform version switcher",
    long_description=Path(__file__).with_name("README.md").read_text(encoding="utf-8"),
    long_description_content_type="text/markdown",
    url="https://github.com/RajChowdhury240/tfswitch",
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
