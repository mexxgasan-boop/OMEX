#pragma once

#include "WhiteoutCore/Api.h"

#include <cstdint>

namespace Whiteout
{
	/** Семь состояний погоды из раздела 7.6 ТЗ. Порядок значений уходит в сеть и в сохранения. */
	enum class EWeather : std::uint8_t
	{
		CalmFrost = 0,       // спокойный мороз
		LightSnow = 1,       // лёгкий снегопад
		ModerateWind = 2,    // умеренный ветер
		StrongWind = 3,      // сильный ветер
		Blizzard = 4,        // снежная буря
		ExtremeBlizzard = 5, // экстремальная метель
		Lull = 6,            // временное улучшение видимости
	};
	inline constexpr int WeatherCount = 7;

	/** Установившиеся параметры погоды. */
	struct FWeatherProfile
	{
		float WindMs = 0.0f;       // средняя скорость ветра, м/с
		float GustFraction = 0.0f; // амплитуда порывов, доля от средней скорости
		float Snowfall = 0.0f;     // снегопад, 0..1
		float Drift = 0.0f;        // перенос снега у земли (позёмка), 0..1
		float VisibilityM = 0.0f;  // дальность видимости, м
		float TempOffsetC = 0.0f;  // поправка к базовой температуре местности, °C
	};

	/**
	 * Полное описание погоды. Сервер реплицирует только эту структуру и только
	 * при смене погоды; текущие значения каждый участник вычисляет сам.
	 */
	struct FWeatherState
	{
		FWeatherProfile From;            // состояние на момент начала перехода
		EWeather To = EWeather::CalmFrost;
		double StartTime = 0.0;          // серверное время начала перехода, с
		float Duration = 0.0f;           // длительность перехода, с
		float BaseTempC = -30.0f;        // базовая температура местности
		float HeadingDeg = 0.0f;         // куда дует ветер, градусы в плоскости мира
		std::uint32_t Seed = 1;          // зерно порывов
	};

	/** Мгновенные значения погоды. */
	struct FWeatherSample
	{
		float WindMs = 0.0f;     // с учётом порыва
		float MeanWindMs = 0.0f;
		float HeadingDeg = 0.0f; // с учётом колебаний направления
		float Snowfall = 0.0f;
		float Drift = 0.0f;
		float VisibilityM = 0.0f;
		float AirTempC = 0.0f;
		float WindChillC = 0.0f; // ощущаемая температура
	};

	WHITEOUTCORE_API const FWeatherProfile& GetWeatherProfile(EWeather Kind);

	/** Погода, установившаяся сразу, без перехода. */
	WHITEOUTCORE_API FWeatherState MakeWeather(EWeather Kind, float BaseTempC, float HeadingDeg, std::uint32_t Seed);

	/**
	 * Начинает переход к новой погоде из того состояния, которое есть сейчас.
	 * Можно вызывать посреди незаконченного перехода: скачка не будет.
	 */
	WHITEOUTCORE_API FWeatherState BeginTransition(const FWeatherState& Current, EWeather To, double ServerTime, float Duration);

	WHITEOUTCORE_API FWeatherSample EvaluateWeather(const FWeatherState& State, double ServerTime);

	/**
	 * Ощущаемая температура по формуле JAG/TI 2001 (Environment Canada, NWS).
	 * Ниже 4,8 км/ч формула не определена, поэтому там плавно сводим её к температуре воздуха.
	 */
	WHITEOUTCORE_API float WindChillC(float AirTempC, float WindMs);

	/**
	 * Множитель скорости ходьбы на ветру. AgainstWind: 1 — ветер в лицо, 0 — сбоку, -1 — в спину.
	 * Передавать средний ветер, а не порывы: сервер и клиент обязаны получить одну и ту же скорость,
	 * иначе персонажа будет дёргать поправками.
	 */
	WHITEOUTCORE_API float WalkFactorInWind(float MeanWindMs, float AgainstWind);
}
