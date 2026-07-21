from setuptools import find_packages, setup

setup(
    name="bowlfeeder_vision_inspector",
    version="0.1.0",
    description=(
        "Cam bien ao dem phoi dau ra dua tren thi giac may tinh cho "
        "Bowl Feeder trong san xuat thong minh."
    ),
    packages=find_packages(exclude=["tests*"]),
    python_requires=">=3.9",
    install_requires=[
        "PySide6",
        "ultralytics",
        "opencv-python",
        "numpy",
        "pyyaml",
        "pyserial",
        "pymodbus",
    ],
)
