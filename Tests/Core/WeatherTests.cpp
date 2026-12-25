#include "TestKit.h"

#include "WhiteoutCore/Noise.h"
#include "WhiteoutCore/Weather.h"

#include <algorithm>

using namespace Whiteout;

namespace
{
	EWeather Kind(int Index)
	{
		return static_cast<EWeather>(Index);
	}

	bool SameSample(const FWeatherSample& A, const FWeatherSample& B)
	{
		return A.WindMs == B.WindMs && A.HeadingDeg == B.HeadingDeg && A.VisibilityM == B.VisibilityM
			&& A.AirTempC == B.AirTempC && A.WindChillC == B.WindChillC && A.Snowfall == B.Snowfall && A.Drift == B.Drift;
	}
}

// Сервер и клиенты вычисляют погоду по одной структуре и обязаны видеть одно и то же,
// с какой бы частотой кадров каждый из них ни работал.
TEST_CASE(Weather_ServerAndClientsSeeTheSame)
{
	const FWeatherState OnServer = BeginTransition(MakeWeather(EWeather::LightSnow, -31.0f, 40.0f, 77U), EWeather::Blizzard, 100.0, 45.0f);
	const FWeatherState OnClient = OnServer; // пришло по сети
	for (double Time = 90.0; Time < 400.0; Time += 0.37)
	{
		EXPECT(SameSample(EvaluateWeather(OnServer, Time), EvaluateWeather(OnClient, Time)));
	}
}

// Рассинхронизация часов на полпинга не должна давать заметной разницы.
TEST_CASE(Weather_SmallClockErrorIsInvisible)
{
	const FWeatherState State = MakeWeather(EWeather::ExtremeBlizzard, -30.0f, 0.0f, 5U);
	float WorstWind = 0.0f;
	for (double Time = 0.0; Time < 600.0; Time += 0.1)
	{
		const float Difference = std::abs(EvaluateWeather(State, Time).WindMs - EvaluateWeather(State, Time + 0.1).WindMs);
		WorstWind = std::max(WorstWind, Difference);
	}
	EXPECT_MSG(WorstWind < 1.5f, "worst wind difference for a 100 ms clock error: " + std::to_string(WorstWind) + " m/s");
}

// Новая погода может начаться посреди перехода к предыдущей: скачка быть не должно.
TEST_CASE(Weather_InterruptedTransitionHasNoJump)
{
	for (int From = 0; From < WeatherCount; ++From)
	{
		for (int Middle = 0; Middle < WeatherCount; ++Middle)
		{
			for (int To = 0; To < WeatherCount; ++To)
			{
				const FWeatherState Start = MakeWeather(Kind(From), -30.0f, 0.0f, 9U);
				const FWeatherState First = BeginTransition(Start, Kind(Middle), 10.0, 40.0f);
				const FWeatherState Second = BeginTransition(First, Kind(To), 27.0, 40.0f);
				const FWeatherSample Before = EvaluateWeather(First, 27.0);
				const FWeatherSample After = EvaluateWeather(Second, 27.0);
				EXPECT_NEAR(Before.WindMs, After.WindMs, 0.001f);
				EXPECT_NEAR(Before.VisibilityM / After.VisibilityM, 1.0f, 0.001f);
				EXPECT_NEAR(Before.AirTempC, After.AirTempC, 0.001f);
			}
		}
	}
}

TEST_CASE(Weather_TransitionArrivesAtTarget)
{
	for (int Index = 0; Index < WeatherCount; ++Index)
	{
		const FWeatherState State = BeginTransition(MakeWeather(EWeather::CalmFrost, -28.0f, 0.0f, 3U), Kind(Index), 50.0, 30.0f);
		const FWeatherSample End = EvaluateWeather(State, 80.0);
		EXPECT_NEAR(End.MeanWindMs, GetWeatherProfile(Kind(Index)).WindMs, 0.001f);
		EXPECT_NEAR(End.VisibilityM / GetWeatherProfile(Kind(Index)).VisibilityM, 1.0f, 0.001f);
	}
}

// Чем сильнее метель, тем хуже видимость и тем холоднее ощущается воздух.
TEST_CASE(Weather_SeverityIsOrdered)
{
	const EWeather Ladder[] = { EWeather::ModerateWind, EWeather::StrongWind, EWeather::Blizzard, EWeather::ExtremeBlizzard };
	for (int Index = 1; Index < 4; ++Index)
	{
		const FWeatherProfile& Milder = GetWeatherProfile(Ladder[Index - 1]);
		const FWeatherProfile& Harsher = GetWeatherProfile(Ladder[Index]);
		EXPECT(Harsher.VisibilityM < Milder.VisibilityM);
		EXPECT(Harsher.WindMs > Milder.WindMs);
		EXPECT(Harsher.Drift > Milder.Drift);
		EXPECT(WindChillC(-30.0f + Harsher.TempOffsetC, Harsher.WindMs) < WindChillC(-30.0f + Milder.TempOffsetC, Milder.WindMs));
	}
	EXPECT(GetWeatherProfile(EWeather::ExtremeBlizzard).VisibilityM < 10.0f);
	EXPECT(GetWeatherProfile(EWeather::Lull).VisibilityM > 1000.0f);
}

TEST_CASE(Weather_GustsStayWithinLimits)
{
	for (int Index = 0; Index < WeatherCount; ++Index)
	{
		const FWeatherProfile& Profile = GetWeatherProfile(Kind(Index));
		const FWeatherState State = MakeWeather(Kind(Index), -30.0f, 0.0f, 1234U);
		double Sum = 0.0;
		int Count = 0;
		for (double Time = 0.0; Time < 3600.0; Time += 0.5)
		{
			const FWeatherSample Sample = EvaluateWeather(State, Time);
			EXPECT(Sample.WindMs >= Profile.WindMs * (1.0f - Profile.GustFraction) - 0.001f);
			EXPECT(Sample.WindMs <= Profile.WindMs * (1.0f + Profile.GustFraction) + 0.001f);
			Sum += static_cast<double>(Sample.WindMs);
			++Count;
		}
		EXPECT_NEAR(Sum / Count / static_cast<double>(Profile.WindMs), 1.0, 0.05);
	}
}

// Сверка с опубликованной таблицей Environment Canada (температура, км/ч -> ощущается как).
TEST_CASE(Weather_WindChillMatchesPublishedTable)
{
	EXPECT_NEAR(WindChillC(-10.0f, 20.0f / 3.6f), -18.0f, 0.5f);
	EXPECT_NEAR(WindChillC(-20.0f, 30.0f / 3.6f), -33.0f, 0.5f);
	EXPECT_NEAR(WindChillC(-30.0f, 40.0f / 3.6f), -48.0f, 0.5f);
	EXPECT_NEAR(WindChillC(-40.0f, 60.0f / 3.6f), -64.0f, 0.5f);
	EXPECT_NEAR(WindChillC(-25.0f, 0.0f), -25.0f, 0.001f);
}

TEST_CASE(Weather_WindChillIsContinuousAtLowWind)
{
	for (float Wind = 0.0f; Wind < 3.0f; Wind += 0.01f)
	{
		EXPECT(std::abs(WindChillC(-35.0f, Wind) - WindChillC(-35.0f, Wind + 0.01f)) < 0.2f);
	}
}

// Против ветра тяжелее, чем поперёк, а поперёк тяжелее, чем по ветру; чем сильнее ветер, тем заметнее.
TEST_CASE(Weather_WalkingAgainstWindIsSlower)
{
	EXPECT_NEAR(WalkFactorInWind(0.0f, 1.0f), 1.0f, 0.0001f);
	float Previous = 1.0f;
	for (float Wind = 1.0f; Wind <= 32.0f; Wind += 1.0f)
	{
		const float Against = WalkFactorInWind(Wind, 1.0f);
		EXPECT(Against < WalkFactorInWind(Wind, 0.0f));
		EXPECT(WalkFactorInWind(Wind, 0.0f) < WalkFactorInWind(Wind, -1.0f));
		EXPECT(Against < Previous);
		Previous = Against;
	}
	EXPECT(WalkFactorInWind(GetWeatherProfile(EWeather::ExtremeBlizzard).WindMs, 1.0f) < 0.5f);
	EXPECT(WalkFactorInWind(GetWeatherProfile(EWeather::LightSnow).WindMs, 1.0f) > 0.98f);
	EXPECT(WalkFactorInWind(200.0f, 5.0f) >= 0.4f); // встать намертво из-за ветра нельзя
}

// Часы клиента и сервера расходятся на доли секунды. За минуту ходьбы на переходе погоды
// набежавшая из-за этого разница пути должна оставаться незаметной.
TEST_CASE(Weather_ClockErrorDoesNotPullTheWalker)
{
	const FWeatherState State = BeginTransition(MakeWeather(EWeather::ModerateWind, -30.0f, 0.0f, 3U), EWeather::Blizzard, 0.0, 60.0f);
	double Drift = 0.0;
	constexpr double Step = 1.0 / 60.0;
	for (double Time = 0.0; Time < 60.0; Time += Step)
	{
		const float OnServer = WalkFactorInWind(EvaluateWeather(State, Time).MeanWindMs, 1.0f);
		const float OnClient = WalkFactorInWind(EvaluateWeather(State, Time + 0.1).MeanWindMs, 1.0f);
		Drift += static_cast<double>(std::abs(OnServer - OnClient)) * 260.0 * Step; // 2,6 м/с
	}
	EXPECT_MSG(Drift < 10.0, "path difference after a minute: " + std::to_string(Drift) + " cm");
}

TEST_CASE(Weather_SurvivesOddInput)
{
	FWeatherState State = MakeWeather(EWeather::Blizzard, -30.0f, 0.0f, 0U);
	State.Duration = -5.0f;
	for (const double Time : { -1.0e6, -0.5, 0.0, 1.0e9 })
	{
		const FWeatherSample Sample = EvaluateWeather(State, Time);
		EXPECT(std::isfinite(Sample.WindMs) && std::isfinite(Sample.VisibilityM) && std::isfinite(Sample.WindChillC));
	}
	EXPECT(std::isfinite(GetWeatherProfile(static_cast<EWeather>(200)).WindMs)); // мусор из сети
}

TEST_CASE(Noise_IsSmoothAndBounded)
{
	float Lowest = 1.0f;
	float Highest = -1.0f;
	for (double X = -50.0; X < 50.0; X += 0.001)
	{
		const float Value = SmoothNoise(42U, X);
		Lowest = std::min(Lowest, Value);
		Highest = std::max(Highest, Value);
		EXPECT(std::abs(Value - SmoothNoise(42U, X + 0.001)) < 0.01f);
	}
	EXPECT(Lowest >= -1.0f && Highest <= 1.0f);
	EXPECT(Lowest < -0.8f && Highest > 0.8f);
}
