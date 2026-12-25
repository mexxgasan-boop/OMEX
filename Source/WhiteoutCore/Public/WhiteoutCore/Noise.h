#pragma once

#include "WhiteoutCore/Api.h"

#include <cstdint>

namespace Whiteout
{
	/**
	 * Гладкий детерминированный шум в диапазоне [-1, 1].
	 *
	 * Одинаковые Seed и X дают одинаковый результат на сервере и на клиентах,
	 * поэтому порывы ветра не нужно передавать по сети: их вычисляет каждый сам.
	 */
	WHITEOUTCORE_API float SmoothNoise(std::uint32_t Seed, double X);

	/** Три октавы SmoothNoise, приведённые к [-1, 1]. */
	WHITEOUTCORE_API float LayeredNoise(std::uint32_t Seed, double X);
}
