# Reproduction

The source used for the clean install came from a fresh shallow fetch of
the public commit below. These commands start in an empty repository with
origin set to the public project.

~~~sh
git fetch --depth=1 origin fd52fa42d2c198630743f16e3406598610ee8f29
git checkout --detach FETCH_HEAD
git submodule update --init --recursive --depth=1
python3.12 -m venv .venv
CMAKE_BUILD_PARALLEL_LEVEL=2 .venv/bin/python -m pip install --disable-pip-version-check .
.venv/bin/python tests/test_zero_volatility_fast.py
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DQUANT_ENABLE_OPENMP=OFF
cmake --build build --target unit_tests -j 2
build/unit_tests --gtest_filter='BlackScholes*:*PortfolioRisk*'
~~~

Run the first Python example in the illustrated README with the same
interpreter. For the API pages, use the guide revision and a TeX installation
with newunicodechar on the search path. The preview used a local package
directory via TEXINPUTS.

~~~sh
(cat Doxyfile; printf '\nOUTPUT_DIRECTORY = ../qp-docs\n') | doxygen -
mkdir -p ../qp-docs/html/docs/images
cp -R docs/images/. ../qp-docs/html/docs/images/
~~~

Open the generated README, follow the interactive example and change the
preset. The [test guide](../../product/DETERMINISTIC_GREEKS.md) describes
how to compare the grid against the installed module. Browser automation
for this review was external to the package.
