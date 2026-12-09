# Builds rastc-encode and librastcdec. tools/build-codec.sh fetches the dependencies.
ASTCENC ?= ../build/deps/astc-encoder
STB ?= ../build/deps/stb
STB_RESIZE ?= ../build/deps/stb_image_resize
OUT ?= ../build/codec
WEBP_CFLAGS ?= $(shell pkg-config --cflags libwebp)
WEBP_LIBS ?= $(shell pkg-config --libs libwebp)
EXTRA_LDFLAGS ?=

CXXFLAGS = -std=c++17 -O3 -DNDEBUG -fPIC -ffp-contract=off -fvisibility=hidden -pthread \
	-DASTCENC_NEON=$(NEON) -DASTCENC_SVE=0 -DASTCENC_SSE=$(SSE) -DASTCENC_AVX=0 \
	-DASTCENC_POPCNT=0 -DASTCENC_F16C=0 -I$(ASTCENC)/Source -I$(STB) -I$(STB_RESIZE)

ARCH := $(shell uname -m)
ifneq (,$(filter arm64 aarch64,$(ARCH)))
NEON := 1
SSE := 0
else
NEON := 0
SSE := 20
endif

LIB_SRC := $(filter-out %astcenccli_%.cpp,$(wildcard $(ASTCENC)/Source/astcenc_*.cpp))
LIB_OBJ := $(patsubst $(ASTCENC)/Source/%.cpp,$(OUT)/obj/%.o,$(LIB_SRC))

all: $(OUT)/rastc-encode $(OUT)/librastcdec.so

$(OUT)/obj/%.o: $(ASTCENC)/Source/%.cpp
	@mkdir -p $(@D)
	$(CXX) $(CXXFLAGS) -c $< -o $@

$(OUT)/rastc-encode: encode.cpp $(LIB_OBJ)
	$(CXX) $(CXXFLAGS) $(WEBP_CFLAGS) $^ -o $@ $(WEBP_LIBS) $(EXTRA_LDFLAGS)

$(OUT)/librastcdec.so: decode.cpp $(LIB_OBJ)
	$(CXX) $(CXXFLAGS) -shared $^ -o $@ $(EXTRA_LDFLAGS)

.PHONY: all
