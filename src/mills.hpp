// The normal Mills ratio R(x) = Phi(-x) / phi(x), for x >= -1/4.
#pragma once
#include <array>

namespace quant::lognormal {
// R(x) is approximated by (1+z) Q(z), z = 8/(x+4.25) - 1.
// The coefficients are in ascending order. tests/test_mills.py verifies
// the polynomial and its divided differences by exact rational arithmetic.
inline constexpr std::array<double, 32> mills_q = {
    0x1.00c785530ab11p-2,   0x1.cfadb5e3691d2p-3,   0x1.4e6796475b334p-3,   0x1.756e8fddc3011p-4,
    0x1.2a869a2534e5ap-5,   0x1.06b8bb671a965p-7,   -0x1.97dea1a6ff084p-11, -0x1.2398e6db5f5adp-10,
    -0x1.2eaaaa566c364p-13, 0x1.0b62530d76035p-13,  0x1.250bd469eb902p-15,  -0x1.28c094151e2b0p-16,
    -0x1.98cc88cc75f49p-18, 0x1.acff079aabfb4p-19,  0x1.edf6b42a4b5e0p-21,  -0x1.726aace306ac0p-21,
    -0x1.95e1227ca8fd5p-24, 0x1.4cccc379dd225p-23,  -0x1.2a447ec3bb294p-27, -0x1.102c6292f8cd8p-25,
    0x1.44d6f811a99c0p-27,  0x1.4935e58122486p-28,  -0x1.f0e9766bc3883p-29, -0x1.79179196be037p-34,
    0x1.07c9fc3a14f04p-30,  -0x1.223678c849dc6p-32, -0x1.8ff99cf21b6b3p-33, 0x1.cbba5ba1a34dfp-34,
    0x1.85d84d1d7ed72p-36,  -0x1.785747f41006ap-36, -0x1.6827514fa275ap-40, 0x1.1abddb3d5de22p-39,
};

inline double mills_ratio(double x) {
    const double scale = 8 / (x + 4.25);
    double q = mills_q.back();
    for (int i = static_cast<int>(mills_q.size()) - 2; i >= 0; --i)
        q = (scale - 1) * q + mills_q[i];
    return scale * q;
}

// Return (R(x) - R(y)) / (y - x), with the limit -R'(x) when x == y.
// Horner evaluation carries Q(z) and its divided difference together.
inline double mills_slope(double x, double y) {
    const double z = 8 / (x + 4.25) - 1;
    const double scale = 8 / (y + 4.25);
    const double u = scale - 1;
    double q = mills_q.back(), slope = 0;
    for (int i = static_cast<int>(mills_q.size()) - 2; i >= 0; --i) {
        slope = u * slope + q;
        q = z * q + mills_q[i];
    }
    return (q + scale * slope) * scale / (x + 4.25);
}
} // namespace quant::lognormal
