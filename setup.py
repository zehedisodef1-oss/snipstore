from setuptools import setup, find_packages

setup(
    name="snipstore",
    version="1.0.0",
    description="📋 Your personal code snippet manager - save, search, run and share from the terminal",
    author="zehedisodef1-oss",
    license="MIT",
    packages=find_packages(),
    python_requires=">=3.7",
    install_requires=[
        "rich>=10.0.0",
        "requests>=2.20.0",
    ],
    entry_points={
        "console_scripts": [
            "snip=snipstore.cli:main",
        ],
    },
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Topic :: Utilities",
        "Topic :: Software Development :: Libraries",
    ],
)
