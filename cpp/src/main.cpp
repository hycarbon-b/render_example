// 独立的最小 CPU 渲染示例。只依赖 C++17 标准库，可单独编成可执行文件。
// 与仓库根目录的 main.cpp、rendercomp 课程包没有链接关系。

#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

struct Vec3 {
    float x;
    float y;
    float z;

    Vec3() : x(0.f), y(0.f), z(0.f) {}
    Vec3(float x_, float y_, float z_) : x(x_), y(y_), z(z_) {}

    Vec3 operator+(const Vec3& b) const { return Vec3(x + b.x, y + b.y, z + b.z); }
    Vec3 operator-(const Vec3& b) const { return Vec3(x - b.x, y - b.y, z - b.z); }
    Vec3 operator*(float s) const { return Vec3(x * s, y * s, z * s); }

    float dot(const Vec3& b) const { return x * b.x + y * b.y + z * b.z; }

    Vec3 normalized() const {
        const float len = std::sqrt(dot(*this));
        if (len <= 0.f) {
            return Vec3();
        }
        return (*this) * (1.f / len);
    }
};

struct Ray {
    Vec3 origin;
    Vec3 direction;
};

static bool hit_sphere(const Ray& ray, const Vec3& center, float radius, float& t_hit) {
    const Vec3 oc = ray.origin - center;
    const float b = oc.dot(ray.direction);
    const float c = oc.dot(oc) - radius * radius;
    const float disc = b * b - c;
    if (disc < 0.f) {
        return false;
    }
    const float s = std::sqrt(disc);
    const float t0 = -b - s;
    if (t0 > 1e-3f) {
        t_hit = t0;
        return true;
    }
    const float t1 = -b + s;
    if (t1 > 1e-3f) {
        t_hit = t1;
        return true;
    }
    return false;
}

static Vec3 shade(const Ray& ray) {
    const Vec3 center(0.f, 0.f, 0.f);
    const float radius = 1.f;
    float t = 0.f;
    if (!hit_sphere(ray, center, radius, t)) {
        const float v = 0.5f * (ray.direction.y + 1.f);
        const Vec3 horizon(0.72f, 0.78f, 0.84f);
        const Vec3 zenith(0.18f, 0.28f, 0.42f);
        return horizon * (1.f - v) + zenith * v;
    }

    const Vec3 hit = ray.origin + ray.direction * t;
    const Vec3 normal = (hit - center).normalized();
    const Vec3 light = Vec3(0.45f, 0.85f, 0.35f).normalized();
    const float ndotl = std::max(0.f, normal.dot(light));
    const Vec3 albedo(0.85f, 0.42f, 0.22f);
    const Vec3 ambient = albedo * 0.12f;
    return ambient + albedo * ndotl;
}

static int clamp_byte(float c) {
    const float x = std::max(0.f, std::min(1.f, c));
    return static_cast<int>(std::lround(x * 255.f));
}

static bool parse_positive_int(const std::string& text, int& out) {
    if (text.empty()) {
        return false;
    }
    std::istringstream in(text);
    int value = 0;
    in >> value;
    if (!in || !in.eof() || value <= 0) {
        return false;
    }
    out = value;
    return true;
}

int main(int argc, char** argv) {
    std::string output_path = "mini_render.ppm";
    int width = 64;
    int height = 48;

    if (argc >= 2) {
        output_path = argv[1];
    }
    if (argc >= 3 && !parse_positive_int(argv[2], width)) {
        std::cerr << "宽度必须是正整数: " << argv[2] << "\n";
        return 2;
    }
    if (argc >= 4 && !parse_positive_int(argv[3], height)) {
        std::cerr << "高度必须是正整数: " << argv[3] << "\n";
        return 2;
    }
    if (argc > 4) {
        std::cerr << "用法: mini_render [输出.ppm] [宽] [高]\n";
        return 2;
    }
    if (width > 512 || height > 512) {
        std::cerr << "宽和高各自不超过 512，避免示例程序写出过大的图像。\n";
        return 2;
    }

    const Vec3 origin(0.f, 0.f, 3.2f);
    const float aspect = static_cast<float>(width) / static_cast<float>(height);
    const float viewport_height = 2.f;
    const float viewport_width = viewport_height * aspect;

    std::vector<unsigned char> pixels(static_cast<size_t>(width) * static_cast<size_t>(height) * 3u);
    std::uint32_t checksum = 2166136261u;

    for (int y = 0; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            const float u = (static_cast<float>(x) + 0.5f) / static_cast<float>(width);
            const float v = (static_cast<float>(y) + 0.5f) / static_cast<float>(height);
            const float px = (u - 0.5f) * viewport_width;
            const float py = (0.5f - v) * viewport_height;
            Ray ray;
            ray.origin = origin;
            ray.direction = Vec3(px, py, -1.f).normalized();
            const Vec3 color = shade(ray);

            const size_t i = (static_cast<size_t>(y) * static_cast<size_t>(width) + static_cast<size_t>(x)) * 3u;
            pixels[i + 0] = static_cast<unsigned char>(clamp_byte(color.x));
            pixels[i + 1] = static_cast<unsigned char>(clamp_byte(color.y));
            pixels[i + 2] = static_cast<unsigned char>(clamp_byte(color.z));
            checksum ^= pixels[i + 0];
            checksum *= 16777619u;
            checksum ^= pixels[i + 1];
            checksum *= 16777619u;
            checksum ^= pixels[i + 2];
            checksum *= 16777619u;
        }
    }

    std::ofstream out(output_path, std::ios::binary);
    if (!out) {
        std::cerr << "无法写入 " << output_path << "\n";
        return 1;
    }
    out << "P6\n" << width << " " << height << "\n255\n";
    out.write(reinterpret_cast<const char*>(pixels.data()), static_cast<std::streamsize>(pixels.size()));
    if (!out) {
        std::cerr << "写入 " << output_path << " 时失败\n";
        return 1;
    }

    std::cout << "mini_render: wrote " << output_path << " (" << width << "x" << height
              << ") checksum=" << checksum << "\n";
    return 0;
}
