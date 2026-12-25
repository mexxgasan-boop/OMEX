#include "TestKit.h"

#include "WhiteoutCore/SnowTracks.h"
#include "WhiteoutCore/Weather.h"

#include <algorithm>
#include <cmath>
#include <random>

using namespace Whiteout;

namespace
{
	constexpr double Pi = 3.14159265358979323846;

	/** Высота стопы при ходьбе: половину цикла стоит, половину переносится. */
	float GaitHeight(double Phase)
	{
		const double Cycle = Phase - std::floor(Phase);
		return Cycle < 0.5 ? 0.0f : static_cast<float>(18.0 * std::sin((Cycle - 0.5) * 2.0 * Pi));
	}

	float LifetimeIn(EWeather Kind)
	{
		const FWeatherProfile& Profile = GetWeatherProfile(Kind);
		return FSnowTracks::LifetimeSeconds(12.0f, Profile.Snowfall, Profile.Drift);
	}

	FTrack MakeTrack(double X, float DepthCm)
	{
		FTrack Track;
		Track.X = X;
		Track.DepthCm = DepthCm;
		return Track;
	}
}

// Сколько шагов сделал персонаж, столько и следов — при любой частоте кадров и дрожании анимации.
TEST_CASE(Tracks_OneContactPerStepAtAnyFrameRate)
{
	std::mt19937 Random(7U);
	std::uniform_real_distribution<float> Jitter(-0.9f, 0.9f);
	for (const double FramesPerSecond : { 20.0, 30.0, 60.0, 144.0, 240.0 })
	{
		FFootContact Foot;
		int Contacts = 0;
		constexpr int Steps = 50;
		constexpr double StepSeconds = 1.05;
		const int Frames = static_cast<int>(Steps * StepSeconds * FramesPerSecond);
		for (int Frame = 0; Frame < Frames; ++Frame)
		{
			const double Phase = 0.5 + Frame / FramesPerSecond / StepSeconds;
			Contacts += Foot.Update(GaitHeight(Phase) + Jitter(Random)) ? 1 : 0;
		}
		EXPECT_MSG(std::abs(Contacts - Steps) <= 1, std::to_string(Contacts) + " contacts at " + std::to_string(FramesPerSecond) + " fps");
	}
}

TEST_CASE(Tracks_StandingStillLeavesOneTrack)
{
	FFootContact Foot;
	int Contacts = 0;
	for (int Frame = 0; Frame < 600; ++Frame)
	{
		Contacts += Foot.Update(0.8f + 0.8f * std::sin(static_cast<float>(Frame) * 0.3f)) ? 1 : 0;
	}
	EXPECT(Contacts == 1);
}

// В тихую погоду по следам можно вернуться, в экстремальную метель — уже нет.
TEST_CASE(Tracks_LifetimeFollowsWeather)
{
	EXPECT(std::isinf(LifetimeIn(EWeather::CalmFrost)));
	EXPECT_MSG(LifetimeIn(EWeather::LightSnow) > 1200.0f, std::to_string(LifetimeIn(EWeather::LightSnow)));
	EXPECT_MSG(LifetimeIn(EWeather::StrongWind) > 60.0f && LifetimeIn(EWeather::StrongWind) < 240.0f, std::to_string(LifetimeIn(EWeather::StrongWind)));
	EXPECT_MSG(LifetimeIn(EWeather::ExtremeBlizzard) > 15.0f && LifetimeIn(EWeather::ExtremeBlizzard) < 60.0f, std::to_string(LifetimeIn(EWeather::ExtremeBlizzard)));
	EXPECT(LifetimeIn(EWeather::Blizzard) < LifetimeIn(EWeather::StrongWind));
}

TEST_CASE(Tracks_FillAndVanish)
{
	FSnowTracks Tracks(64);
	Tracks.Add(MakeTrack(0.0, 12.0f));
	EXPECT(Tracks.Advance(0.1f, 0.0f, 0.0f)); // новый след — перерисовать
	EXPECT(!Tracks.Advance(0.1f, 0.0f, 0.0f)); // ничего не изменилось
	const float Lifetime = FSnowTracks::LifetimeSeconds(12.0f, 1.0f, 1.0f);
	float Previous = 0.0f;
	for (float Time = 0.0f; Time < Lifetime * 0.9f; Time += 0.1f)
	{
		Tracks.Advance(0.1f, 1.0f, 1.0f);
		EXPECT(!Tracks.Tracks().empty());
		if (!Tracks.Tracks().empty())
		{
			EXPECT(Tracks.Tracks()[0].Fill >= Previous);
			Previous = Tracks.Tracks()[0].Fill;
		}
	}
	for (float Time = 0.0f; Time < Lifetime * 0.2f; Time += 0.1f)
	{
		Tracks.Advance(0.1f, 1.0f, 1.0f);
	}
	EXPECT(Tracks.Tracks().empty());
}

TEST_CASE(Tracks_OldestIsForgottenFirst)
{
	FSnowTracks Tracks(3);
	for (int Index = 0; Index < 5; ++Index)
	{
		Tracks.Add(MakeTrack(Index, 5.0f));
	}
	EXPECT(Tracks.Tracks().size() == 3U);
	EXPECT_NEAR(Tracks.Tracks().front().X, 2.0, 0.0);
	EXPECT_NEAR(Tracks.Tracks().back().X, 4.0, 0.0);
	Tracks.Add(MakeTrack(9.0, 0.0f)); // без глубины следа нет
	EXPECT(Tracks.Tracks().size() == 3U);
}
