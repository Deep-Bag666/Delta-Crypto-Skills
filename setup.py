#!/usr/bin/env python3
"""
Setup script for Delta Exchange Crypto Trading Skills.
"""

from setuptools import setup, find_packages
from pathlib import Path

this_directory = Path(__file__).parent
long_description = (this_directory / "README.md").read_text()

setup(
    name="delta-crypto-skills",
    version="1.0.0",
    author="Deep Bag",
    author_email="deepbag@example.com",
    description="Crypto trading skills for Delta Exchange perpetual futures",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/deepbag/delta-crypto-skills",
    packages=find_packages(where="skills"),
    package_dir={"": "skills"},
    py_modules=["delta_client"],
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Intended Audience :: Financial and Insurance Industry",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Office/Business :: Financial :: Investment",
        "Topic :: Software Development :: Libraries :: Python Modules",
    ],
    python_requires=">=3.8",
    install_requires=[
        # Standard library only - no external dependencies!
    ],
    extras_require={
        "dev": [
            "pytest>=7.0",
            "markdownlint-cli>=0.35",
        ],
    },
    entry_points={
        "console_scripts": [
            "crypto-scanner=crypto_scanner.scan:main",
            "crypto-news=crypto_news.news:main",
            "crypto-entry=crypto_entry.entry:main",
            "crypto-exit=crypto_exit.exit:main",
            "crypto-timemachine=crypto_timemachine.timemachine:main",
            "crypto-budget=crypto_budget.size:main",
            "crypto-risk=crypto_risk.check:main",
            "crypto-broker=crypto_broker.ticket:main",
            "crypto-alerts=crypto_alerts.alerts:main",
            "crypto-analyst=crypto_analyst.metrics:main",
            "crypto-whales=crypto_whales.whales:main",
        ],
    },
    include_package_data=True,
    package_data={
        "": ["../trader/*.json", "../trader/*.example.json"],
    },
)