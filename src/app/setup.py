from setuptools import setup, find_packages

setup(
    name="rat-monitor",
    version="0.1.0",
    packages=find_packages(),
    entry_points={"console_scripts": ["rat-monitor=rat_monitor.daemon:main"]},
)

