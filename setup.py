from setuptools import setup, find_packages

setup(
    name="tfswitch",
    version="1.1.1",
    description="Interactive Terraform version switcher",
    long_description=open("README.md").read(),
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
