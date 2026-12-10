// Encodes image files into renpy-handheld containers (see runtime/renpy_handheld/container.py).
//
// Reads one job per line from stdin, tab separated:
//   id path offset length block quality scale mipmaps expand divisor max_texture min_pixels
// offset and length locate the image inside path, so archives need no extraction.
// Writes one frame per job to stdout: u32 id, u32 status, u32 length, then length bytes.
// Status 0 is a container, 1 means keep the original (payload is the reason), 2 is an error.
//
// Usage: rastc-encode [threads]

#include <algorithm>
#include <cmath>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <map>
#include <memory>
#include <mutex>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <tuple>
#include <vector>

#include <webp/decode.h>

#include "astcenc.h"

#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_PNG
#define STBI_ONLY_JPEG
#define STBI_MAX_DIMENSIONS 32768
#include "stb_image.h"

#define STB_IMAGE_RESIZE_IMPLEMENTATION
#include "stb_image_resize2.h"

namespace {

constexpr uint16_t kPremultiplied = 1;
constexpr uint16_t kOpaque = 2;

// Decoded pixels held by all workers. A larger image waits and then runs alone.
constexpr int64_t kPixelBudget = 24 * 1000 * 1000;

struct Job {
    uint32_t id = 0;
    std::string path;
    uint64_t offset = 0, length = 0;
    int block_w = 0, block_h = 0;
    float quality = 0, scale = 1;
    bool mipmaps = true;
    int expand = 8, divisor = 1, max_texture = 4096;
    int64_t min_pixels = 0;
};

struct Image {
    int w = 0, h = 0;
    std::vector<uint8_t> px;
    Image() = default;
    Image(int w_, int h_) : w(w_), h(h_), px(size_t(w_) * h_ * 4) {}
    uint8_t *row(int y) { return px.data() + size_t(y) * w * 4; }
    const uint8_t *row(int y) const { return px.data() + size_t(y) * w * 4; }
};

struct KeepOriginal : std::runtime_error {
    using std::runtime_error::runtime_error;
};

class Budget {
public:
    void acquire(int64_t n) {
        std::unique_lock<std::mutex> lock(m_);
        cv_.wait(lock, [&] { return used_ == 0 || used_ + n <= kPixelBudget; });
        used_ += n;
    }
    void release(int64_t n) {
        { std::lock_guard<std::mutex> lock(m_); used_ -= n; }
        cv_.notify_all();
    }
private:
    std::mutex m_;
    std::condition_variable cv_;
    int64_t used_ = 0;
} budget;

struct BudgetHold {
    int64_t n;
    explicit BudgetHold(int64_t n_) : n(n_) { budget.acquire(n); }
    ~BudgetHold() { budget.release(n); }
};

std::vector<uint8_t> read_range(const Job &job) {
    std::unique_ptr<FILE, int (*)(FILE *)> f(fopen(job.path.c_str(), "rb"), fclose);
    if (!f) throw std::runtime_error("cannot open " + job.path);
    if (fseeko(f.get(), off_t(job.offset), SEEK_SET)) throw std::runtime_error("cannot seek in " + job.path);
    std::vector<uint8_t> data(job.length);
    if (fread(data.data(), 1, data.size(), f.get()) != data.size()) throw std::runtime_error("short read in " + job.path);
    return data;
}

bool is_webp(const std::vector<uint8_t> &d) {
    return d.size() > 12 && !memcmp(d.data(), "RIFF", 4) && !memcmp(d.data() + 8, "WEBP", 4);
}

void probe(const std::vector<uint8_t> &d, int &w, int &h) {
    if (is_webp(d)) {
        WebPBitstreamFeatures f;
        if (WebPGetFeatures(d.data(), d.size(), &f) != VP8_STATUS_OK) throw KeepOriginal("unreadable WebP");
        if (f.has_animation) throw KeepOriginal("animated WebP");
        w = f.width; h = f.height;
        return;
    }
    int n;
    if (!stbi_info_from_memory(d.data(), int(d.size()), &w, &h, &n)) throw KeepOriginal("unsupported image format");
}

Image decode(const std::vector<uint8_t> &d, int w, int h) {
    Image im(w, h);
    if (is_webp(d)) {
        if (!WebPDecodeRGBAInto(d.data(), d.size(), im.px.data(), im.px.size(), w * 4))
            throw std::runtime_error("WebP decoding failed");
        return im;
    }
    int dw, dh, n;
    std::unique_ptr<stbi_uc, void (*)(void *)> p(stbi_load_from_memory(d.data(), int(d.size()), &dw, &dh, &n, 4), stbi_image_free);
    if (!p) throw std::runtime_error(std::string("decoding failed: ") + stbi_failure_reason());
    memcpy(im.px.data(), p.get(), im.px.size());
    return im;
}

int gcd(int a, int b) { return b ? gcd(b, a % b) : a; }

struct Rect { int x, y, w, h; };

// Same rule as Ren'Py's optimize_texture_bounds: the non-transparent area plus a margin, here
// also aligned so that the scaled texture covers a whole number of source pixels.
Rect find_bounds(const Image &im, const Job &job, bool &opaque) {
    int x0 = im.w, y0 = im.h, x1 = 0, y1 = 0;
    opaque = true;
    for (int y = 0; y < im.h; y++) {
        const uint8_t *r = im.row(y);
        int a = 0, b = im.w;
        while (a < im.w && !r[a * 4 + 3]) a++;
        if (a == im.w) { opaque = false; continue; }
        while (!r[(b - 1) * 4 + 3]) b--;
        for (int x = 0; opaque && x < im.w; x++) opaque = r[x * 4 + 3] == 255;
        x0 = std::min(x0, a); x1 = std::max(x1, b);
        y0 = std::min(y0, y); y1 = y + 1;
    }
    if (x1 <= x0) { x0 = y0 = 0; x1 = y1 = 1; }

    int align = std::max(job.divisor, 1);
    float inverse = 1.0f / job.scale;
    if (std::fabs(inverse - std::round(inverse)) < 1e-4f) {
        int n = std::max(1, int(std::round(inverse)));
        align = align / gcd(align, n) * n;
    }
    x0 = std::max(x0 - job.expand, 0) / align * align;
    y0 = std::max(y0 - job.expand, 0) / align * align;
    x1 = std::min((x1 + job.expand + align - 1) / align * align, im.w);
    y1 = std::min((y1 + job.expand + align - 1) / align * align, im.h);
    return {x0, y0, x1 - x0, y1 - y0};
}

Image crop_premultiplied(const Image &im, const Rect &r) {
    Image out(r.w, r.h);
    for (int y = 0; y < r.h; y++) {
        const uint8_t *s = im.row(r.y + y) + size_t(r.x) * 4;
        uint8_t *d = out.row(y);
        for (int x = 0; x < r.w; x++, s += 4, d += 4) {
            unsigned a = s[3];
            for (int c = 0; c < 3; c++) d[c] = uint8_t((s[c] * a + 127) / 255);
            d[3] = uint8_t(a);
        }
    }
    return out;
}

Image resize(const Image &im, int w, int h, stbir_filter filter) {
    Image out(w, h);
    if (!stbir_resize(im.px.data(), im.w, im.h, 0, out.px.data(), w, h, 0, STBIR_RGBA_PM, STBIR_TYPE_UINT8, STBIR_EDGE_CLAMP, filter))
        throw std::bad_alloc();
    // Negative filter lobes can leave colour above alpha, which is not a valid premultiplied pixel.
    for (size_t i = 0; i < out.px.size(); i += 4)
        for (int c = 0; c < 3; c++) out.px[i + c] = std::min(out.px[i + c], out.px[i + 3]);
    return out;
}

Image crop(const Image &im, const Rect &r) {
    if (!r.x && !r.y && r.w == im.w && r.h == im.h) return im;
    Image out(r.w, r.h);
    for (int y = 0; y < r.h; y++) memcpy(out.row(y), im.row(r.y + y) + size_t(r.x) * 4, size_t(r.w) * 4);
    return out;
}

void check(astcenc_error e) {
    if (e != ASTCENC_SUCCESS) throw std::runtime_error(std::string("astcenc: ") + astcenc_get_error_string(e));
}

// Searches less than astcenc's fastest preset, for handhelds that convert a whole game themselves.
void limit_search(astcenc_config &config) {
    config.tune_block_mode_limit = 20;
    config.tune_refinement_limit = 1;
    config.tune_candidate_limit = 1;
    config.tune_2partition_index_limit = 2;
    config.tune_2partitioning_candidate_limit = 1;
}

// Owns the read-only tables that the workers' contexts share. Lives until exit.
const astcenc_context *root_context(int bw, int bh, float quality) {
    static std::mutex m;
    static std::map<std::tuple<int, int, float>, astcenc_context *> roots;
    std::lock_guard<std::mutex> lock(m);
    astcenc_context *&ctx = roots[{bw, bh, quality}];
    if (!ctx) {
        astcenc_config config;
        check(astcenc_config_init(ASTCENC_PRF_LDR, bw, bh, 1, std::max(quality, 0.0f), ASTCENC_FLG_USE_DECODE_UNORM8, &config));
        if (quality < 0) limit_search(config);
        check(astcenc_context_alloc(&config, 1, &ctx, nullptr));
    }
    return ctx;
}

class Encoder {
public:
    ~Encoder() { if (ctx_) astcenc_context_free(ctx_); }

    void configure(int bw, int bh, float quality) {
        if (ctx_ && bw == bw_ && bh == bh_ && quality == quality_) return;
        if (ctx_) { astcenc_context_free(ctx_); ctx_ = nullptr; }
        check(astcenc_context_alloc(nullptr, 1, &ctx_, root_context(bw, bh, quality)));
        bw_ = bw; bh_ = bh; quality_ = quality;
    }

    void append(Image &im, std::vector<uint8_t> &out) {
        size_t size = size_t((im.w + bw_ - 1) / bw_) * ((im.h + bh_ - 1) / bh_) * 16;
        size_t at = out.size();
        out.resize(at + size);
        void *slice = im.px.data();
        astcenc_image image{unsigned(im.w), unsigned(im.h), 1, ASTCENC_TYPE_U8, &slice};
        astcenc_swizzle swizzle{ASTCENC_SWZ_R, ASTCENC_SWZ_G, ASTCENC_SWZ_B, ASTCENC_SWZ_A};
        check(astcenc_compress_image(ctx_, &image, &swizzle, out.data() + at, size, 0));
        check(astcenc_compress_reset(ctx_));
    }

private:
    astcenc_context *ctx_ = nullptr;
    int bw_ = 0, bh_ = 0;
    float quality_ = 0;
};

template <typename T> void put(std::vector<uint8_t> &out, T v) {
    const uint8_t *p = reinterpret_cast<const uint8_t *>(&v);
    out.insert(out.end(), p, p + sizeof(T));
}

// Splits a logical length into pieces whose textures, with a one texel border, fit the limit.
std::vector<int> split(int logical, double ratio, int limit) {
    int texels = int(std::ceil(logical * ratio));
    int pieces = texels <= limit ? 1 : int(std::ceil(double(texels) / (limit - 4)));
    std::vector<int> edges;
    for (int i = 0; i <= pieces; i++) edges.push_back(int(int64_t(logical) * i / pieces));
    return edges;
}

struct Span { int start, size; float t0, t1; };

Span texel_span(int l0, int l1, int logical, double ratio, int texels) {
    double a = l0 * ratio, b = l1 * ratio;
    int start = l0 == 0 ? 0 : std::max(int(std::floor(a)) - 1, 0);
    int end = l1 == logical ? texels : std::min(int(std::ceil(b)) + 1, texels);
    return {start, end - start, float((a - start) / (end - start)), float((b - start) / (end - start))};
}

std::vector<uint8_t> encode(const Job &job, Encoder &encoder) {
    std::vector<uint8_t> file = read_range(job);
    int w, h;
    probe(file, w, h);
    if (int64_t(w) * h < job.min_pixels) throw KeepOriginal("below the size threshold");

    BudgetHold hold(int64_t(w) * h);

    bool opaque;
    Rect b;
    Image full;
    {
        Image source = decode(file, w, h);
        std::vector<uint8_t>().swap(file);
        b = find_bounds(source, job, opaque);
        full = crop_premultiplied(source, b);
    }

    int tw = std::max(1, int(std::lround(b.w * double(job.scale))));
    int th = std::max(1, int(std::lround(b.h * double(job.scale))));
    if (tw != b.w || th != b.h) full = resize(full, tw, th, STBIR_FILTER_CATMULLROM);

    double rx = double(tw) / b.w, ry = double(th) / b.h;
    std::vector<int> xs = split(b.w, rx, job.max_texture), ys = split(b.h, ry, job.max_texture);

    encoder.configure(job.block_w, job.block_h, job.quality);

    std::vector<uint8_t> table, blocks;
    for (size_t j = 0; j + 1 < ys.size(); j++) {
        for (size_t i = 0; i + 1 < xs.size(); i++) {
            Span sx = texel_span(xs[i], xs[i + 1], b.w, rx, tw);
            Span sy = texel_span(ys[j], ys[j + 1], b.h, ry, th);
            Image level = crop(full, {sx.start, sy.start, sx.size, sy.size});

            size_t start = blocks.size();
            uint32_t levels = 0;
            while (true) {
                encoder.append(level, blocks);
                levels++;
                if (!job.mipmaps || (level.w == 1 && level.h == 1)) break;
                level = resize(level, std::max(level.w / 2, 1), std::max(level.h / 2, 1), STBIR_FILTER_BOX);
            }

            for (int v : {xs[i], ys[j], xs[i + 1] - xs[i], ys[j + 1] - ys[j]}) put(table, uint32_t(v));
            for (float v : {sx.t0, sy.t0, sx.t1, sy.t1}) put(table, v);
            put(table, uint32_t(sx.size)); put(table, uint32_t(sy.size));
            put(table, levels); put(table, uint32_t(blocks.size() - start));
        }
    }

    std::vector<uint8_t> out;
    const char magic[] = "RPYASTC1";
    out.insert(out.end(), magic, magic + 8);
    for (int v : {w, h, b.x, b.y, b.w, b.h}) put(out, uint32_t(v));
    put(out, uint8_t(job.block_w)); put(out, uint8_t(job.block_h));
    put(out, uint16_t(kPremultiplied | (opaque ? kOpaque : 0)));
    put(out, uint32_t((xs.size() - 1) * (ys.size() - 1)));
    out.insert(out.end(), table.begin(), table.end());
    out.insert(out.end(), blocks.begin(), blocks.end());
    return out;
}

std::mutex input_lock, output_lock;

bool next_job(Job &job) {
    std::string line;
    {
        std::lock_guard<std::mutex> lock(input_lock);
        if (!std::getline(std::cin, line)) return false;
    }
    std::vector<std::string> f;
    std::stringstream ss(line);
    for (std::string part; std::getline(ss, part, '\t');) f.push_back(part);
    if (f.size() != 12) { fprintf(stderr, "rastc-encode: malformed job: %s\n", line.c_str()); exit(2); }
    job.id = uint32_t(std::stoul(f[0]));
    job.path = f[1];
    job.offset = std::stoull(f[2]); job.length = std::stoull(f[3]);
    if (sscanf(f[4].c_str(), "%dx%d", &job.block_w, &job.block_h) != 2) { fprintf(stderr, "rastc-encode: bad block size\n"); exit(2); }
    job.quality = std::stof(f[5]); job.scale = std::stof(f[6]);
    job.mipmaps = f[7] == "1";
    job.expand = std::stoi(f[8]); job.divisor = std::stoi(f[9]);
    job.max_texture = std::stoi(f[10]); job.min_pixels = std::stoll(f[11]);
    return true;
}

void reply(uint32_t id, uint32_t status, const void *data, size_t size) {
    uint32_t head[3] = {id, status, uint32_t(size)};
    std::lock_guard<std::mutex> lock(output_lock);
    if (fwrite(head, sizeof head, 1, stdout) != 1 || fwrite(data, 1, size, stdout) != size || fflush(stdout)) exit(3);
}

void worker() {
    Encoder encoder;
    Job job;
    while (next_job(job)) {
        try {
            std::vector<uint8_t> out = encode(job, encoder);
            reply(job.id, 0, out.data(), out.size());
        } catch (const KeepOriginal &e) {
            reply(job.id, 1, e.what(), strlen(e.what()));
        } catch (const std::exception &e) {
            reply(job.id, 2, e.what(), strlen(e.what()));
        }
    }
}

}  // namespace

int main(int argc, char **argv) {
    int threads = argc > 1 ? atoi(argv[1]) : int(std::thread::hardware_concurrency());
    std::vector<std::thread> pool;
    for (int i = 0; i < std::max(threads, 1); i++) pool.emplace_back(worker);
    for (auto &t : pool) t.join();
    return 0;
}
