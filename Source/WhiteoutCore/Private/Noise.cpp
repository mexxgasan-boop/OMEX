#include "WhiteoutCore/Noise.h"

#include <cmath>

namespace Whiteout
{
	namespace
	{
		std::uint32_t MixBits(std::uint32_t Value)
		{
			Value ^= Value >> 16;
			Value *= 0x7feb352dU;
			Value ^= Value >> 15;
			Value *= 0x846ca68bU;
			Value ^= Value >> 16;
			return Value;
		}

		/** Псевдослучайное значение [-1, 1] в целочисленном узле решётки. */
		float LatticeValue(std::uint32_t Seed, std::int64_t Cell)
		{
			const std::uint32_t Low = static_cast<std::uint32_t>(Cell & 0xffffffffLL);
			const std::uint32_t High = static_cast<std::uint32_t>((Cell >> 32) & 0xffffffffLL);
			const std::uint32_t Bits = MixBits(MixBits(Seed ^ Low) + High * 0x9e3779b9U + 0x632be5abU);
			return static_cast<float>(static_cast<double>(Bits) / 4294967295.0 * 2.0 - 1.0);
		}
	}

	float SmoothNoise(std::uint32_t Seed, double X)
	{
		const double Floor = std::floor(X);
		const std::int64_t Cell = static_cast<std::int64_t>(Floor);
		const float T = static_cast<float>(X - Floor);
		const float Blend = T * T * T * (T * (T * 6.0f - 15.0f) + 10.0f);

		const float A = LatticeValue(Seed, Cell);
		const float B = LatticeValue(Seed, Cell + 1);
		return A + (B - A) * Blend;
	}

	float LayeredNoise(std::uint32_t Seed, double X)
	{
		constexpr float Weight1 = 1.0f;
		constexpr float Weight2 = 0.5f;
		constexpr float Weight3 = 0.25f;

		const float Sum = Weight1 * SmoothNoise(Seed, X)
			+ Weight2 * SmoothNoise(Seed + 101U, X * 2.17)
			+ Weight3 * SmoothNoise(Seed + 211U, X * 4.73);
		return Sum / (Weight1 + Weight2 + Weight3);
	}
}
