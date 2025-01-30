CXXFLAGS=-std=c++20 -Wall -Wextra -O3 -pthread
all: build/engine.so build/feed
build:
	mkdir -p build
build/engine.so: native/engine.cpp | build
	$(CXX) $(CXXFLAGS) -fPIC -shared $< -o $@
build/feed: native/feed.c | build
	$(CC) -std=c17 -Wall -Wextra -O2 $< -o $@
build/bench: native/engine.cpp | build
	$(CXX) $(CXXFLAGS) -DBENCH $< -o $@
bench: build/bench
	./build/bench
test: all
	python3 -m unittest discover -s tests -v
run: all
	python3 -m uvicorn app:app
.PHONY: test bench run all
