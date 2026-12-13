CXX ?= g++
# Portable optimised build by default. -O3 matters: at -O2 the invert loop is
# not fully vectorised and runs roughly 10x slower.
# Pass NATIVE=1 to also tune for the build machine's CPU.
CXXFLAGS = -O3 -std=c++17 -Wall -Wextra
ifeq ($(NATIVE),1)
CXXFLAGS += -march=native
endif
TARGET = cpp_bench

# stb is pinned to a fixed commit so builds are reproducible.
STB_COMMIT = 21866938dc8288aec83f31bb02e655a0d3847cd7
STB_DIR = stb
STB_IMAGE = $(STB_DIR)/stb_image.h
STB_IMAGE_WRITE = $(STB_DIR)/stb_image_write.h
STB_URL_BASE = https://raw.githubusercontent.com/nothings/stb/$(STB_COMMIT)

.PHONY: all clean

all: $(TARGET)

$(STB_DIR):
	mkdir -p $(STB_DIR)

$(STB_IMAGE): | $(STB_DIR)
	curl -fsSL $(STB_URL_BASE)/stb_image.h -o $@

$(STB_IMAGE_WRITE): | $(STB_DIR)
	curl -fsSL $(STB_URL_BASE)/stb_image_write.h -o $@

$(TARGET): main.cpp $(STB_IMAGE) $(STB_IMAGE_WRITE)
	$(CXX) $(CXXFLAGS) -I$(STB_DIR) -o $@ main.cpp -lm

clean:
	rm -f $(TARGET)
	rm -rf $(STB_DIR)
