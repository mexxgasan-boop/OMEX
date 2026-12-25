#include "WhiteoutCore/Weather.h"

#include "WhiteoutCore/Noise.h"

#include <algorithm>
#include <cmath>

namespace Whiteout
{
	namespace
	{
		// Опорные значения: позёмка начинается примерно с 7-8 м/с, общая метель — с 10-12 м/с;
		// метеослужбы называют бурей ветер от 16 м/с при видимости менее 400 м; ураган — от 33 м/с.
		// Ясная тихая ночь холоднее снегопада: облака удерживают тепло.
		constexpr FWeatherProfile Profiles[WeatherCount] = {
			// ветер  порывы  снегопад  позёмка  видимость  Δt
			{   1.5f,  0.20f,    0.00f,   0.00f,   8000.0f, -4.0f }, // CalmFrost
			{   3.0f,  0.25f,    0.30f,   0.05f,   1200.0f,  2.0f }, // LightSnow
			{   9.0f,  0.30f,    0.15f,   0.35f,    600.0f,  0.0f }, // ModerateWind
			{  16.0f,  0.35f,    0.25f,   0.70f,    180.0f, -2.0f }, // StrongWind
			{  23.0f,  0.35f,    0.80f,   0.90f,     40.0f, -3.0f }, // Blizzard
			{  32.0f,  0.30f,    1.00f,   1.00f,      6.0f, -6.0f }, // ExtremeBlizzard
			{   5.0f,  0.25f,    0.05f,   0.10f,   2500.0f, -1.0f }, // Lull
		};

		constexpr double GustPeriodSeconds = 7.0;
		constexpr double VeerPeriodSeconds = 23.0;
		constexpr float VeerAmplitudeDeg = 14.0f;

		float Lerp(float A, float B, float T)
		{
			return A + (B - A) * T;
		}

		/** Видимость воспринимается логарифмически: 8 км -> 4 км почти незаметно, 40 м -> 6 м меняет всё. */
		float LerpLog(float A, float B, float T)
		{
			return std::exp(Lerp(std::log(std::max(A, 1.0f)), std::log(std::max(B, 1.0f)), T));
		}

		float TransitionAlpha(const FWeatherState& State, double ServerTime)
		{
			if (State.Duration <= 0.0f)
			{
				return 1.0f;
			}
			const float T = static_cast<float>(std::clamp((ServerTime - State.StartTime) / static_cast<double>(State.Duration), 0.0, 1.0));
			return T * T * (3.0f - 2.0f * T);
		}

		FWeatherProfile BlendedProfile(const FWeatherState& State, double ServerTime)
		{
			const FWeatherProfile& Target = GetWeatherProfile(State.To);
			const float T = TransitionAlpha(State, ServerTime);

			FWeatherProfile Result;
			Result.WindMs = Lerp(State.From.WindMs, Target.WindMs, T);
			Result.GustFraction = Lerp(State.From.GustFraction, Target.GustFraction, T);
			Result.Snowfall = Lerp(State.From.Snowfall, Target.Snowfall, T);
			Result.Drift = Lerp(State.From.Drift, Target.Drift, T);
			Result.VisibilityM = LerpLog(State.From.VisibilityM, Target.VisibilityM, T);
			Result.TempOffsetC = Lerp(State.From.TempOffsetC, Target.TempOffsetC, T);
			return Result;
		}
	}

	const FWeatherProfile& GetWeatherProfile(EWeather Kind)
	{
		const int Index = std::clamp(static_cast<int>(Kind), 0, WeatherCount - 1);
		return Profiles[Index];
	}

	FWeatherState MakeWeather(EWeather Kind, float BaseTempC, float HeadingDeg, std::uint32_t Seed)
	{
		FWeatherState State;
		State.From = GetWeatherProfile(Kind);
		State.To = Kind;
		State.BaseTempC = BaseTempC;
		State.HeadingDeg = HeadingDeg;
		State.Seed = Seed;
		return State;
	}

	FWeatherState BeginTransition(const FWeatherState& Current, EWeather To, double ServerTime, float Duration)
	{
		FWeatherState Next = Current;
		Next.From = BlendedProfile(Current, ServerTime);
		Next.To = To;
		Next.StartTime = ServerTime;
		Next.Duration = std::max(Duration, 0.0f);
		return Next;
	}

	FWeatherSample EvaluateWeather(const FWeatherState& State, double ServerTime)
	{
		const FWeatherProfile Now = BlendedProfile(State, ServerTime);
		const float Gust = LayeredNoise(State.Seed, ServerTime / GustPeriodSeconds);
		const float Veer = SmoothNoise(State.Seed + 7919U, ServerTime / VeerPeriodSeconds);

		FWeatherSample Sample;
		Sample.MeanWindMs = Now.WindMs;
		Sample.WindMs = std::max(0.0f, Now.WindMs * (1.0f + Now.GustFraction * Gust));
		Sample.HeadingDeg = State.HeadingDeg + VeerAmplitudeDeg * Veer;
		Sample.Snowfall = Now.Snowfall;
		Sample.Drift = Now.Drift;
		Sample.VisibilityM = Now.VisibilityM;
		Sample.AirTempC = State.BaseTempC + Now.TempOffsetC;
		Sample.WindChillC = WindChillC(Sample.AirTempC, Sample.WindMs);
		return Sample;
	}

	float WindChillC(float AirTempC, float WindMs)
	{
		constexpr float MinWindKmh = 4.8f;
		const float WindKmh = std::max(WindMs, 0.0f) * 3.6f;

		const auto Formula = [AirTempC](float Kmh)
		{
			const float P = std::pow(Kmh, 0.16f);
			return 13.12f + 0.6215f * AirTempC - 11.37f * P + 0.3965f * AirTempC * P;
		};

		const float Chill = WindKmh >= MinWindKmh
			? Formula(WindKmh)
			: Lerp(AirTempC, Formula(MinWindKmh), WindKmh / MinWindKmh);
		return std::min(Chill, AirTempC);
	}

	float WalkFactorInWind(float MeanWindMs, float AgainstWind)
	{
		// Сопротивление воздуха растёт как квадрат скорости. 32 м/с — экстремальная метель:
		// в лицо остаётся меньше половины скорости, в спину человек идёт почти как обычно.
		constexpr float ExtremeWindMs = 32.0f;
		const float Ratio = std::max(MeanWindMs, 0.0f) / ExtremeWindMs;
		const float Facing = std::clamp(AgainstWind, -1.0f, 1.0f);
		return std::clamp(1.0f - Ratio * Ratio * (0.30f + 0.25f * Facing), 0.4f, 1.0f);
	}
}
