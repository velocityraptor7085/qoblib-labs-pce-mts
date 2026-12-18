PY = .venv/bin/python
CXXFLAGS = -std=c++17 -O3 -Wall -Wextra

build/mts.so: mts.cpp
	mkdir -p build
	$(CXX) $(CXXFLAGS) -shared -fPIC $< -o $@

test: build/mts.so
	$(CXX) $(CXXFLAGS) -DSELF_TEST mts.cpp -o build/test-mts
	./build/test-mts
	$(PY) -m unittest -v

local: build/mts.so
	$(PY) run.py --scope all --trials 5 --workers 4
