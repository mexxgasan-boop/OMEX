#include "TestKit.h"

#include "WhiteoutCore/Room.h"
#include "WhiteoutCore/Thermal.h"
#include "WhiteoutCore/Weather.h"

#include <algorithm>
#include <cmath>

using namespace Whiteout;

namespace
{
	constexpr float Step = 0.25f; // сервер считает 4 раза в секунду

	FThermalEnvironment Outdoors(EWeather Kind, float BaseTempC)
	{
		const FWeatherProfile& Profile = GetWeatherProfile(Kind);
		FThermalEnvironment Environment;
		Environment.AirTempC = BaseTempC + Profile.TempOffsetC;
		Environment.WindMs = Profile.WindMs;
		Environment.Snowfall = std::max(Profile.Snowfall, Profile.Drift);
		return Environment;
	}

	struct FTimeline
	{
		float ToChilled = -1.0f;
		float ToMild = -1.0f;
		float ToModerate = -1.0f;
		float ToSevere = -1.0f;
	};

	FTimeline Simulate(FThermalBody Body, const FThermalEnvironment& Environment, const FClothing& Clothing, float Met, float MaxSeconds)
	{
		FTimeline Result;
		for (float Time = 0.0f; Time < MaxSeconds; Time += Step)
		{
			const EColdStage Stage = StepThermal(Body, Environment, Clothing, Met, Step).Stage;
			if (Stage >= EColdStage::Chilled && Result.ToChilled < 0.0f) { Result.ToChilled = Time; }
			if (Stage >= EColdStage::Mild && Result.ToMild < 0.0f) { Result.ToMild = Time; }
			if (Stage >= EColdStage::Moderate && Result.ToModerate < 0.0f) { Result.ToModerate = Time; }
			if (Stage >= EColdStage::Severe && Result.ToSevere < 0.0f) { Result.ToSevere = Time; break; }
		}
		return Result;
	}
}

// Дома в тепле с человеком ничего не происходит, сколько бы он там ни сидел.
TEST_CASE(Thermal_StableIndoors)
{
	FThermalBody Body;
	FThermalEnvironment Warm;
	Warm.AirTempC = 20.0f;
	for (float Time = 0.0f; Time < 7200.0f; Time += Step)
	{
		StepThermal(Body, Warm, Outfit::Work, Activity::LightWork, Step);
	}
	EXPECT_MSG(Body.CoreC > 36.5f && Body.CoreC < 37.6f, "core " + std::to_string(Body.CoreC));
	EXPECT(Body.Frostbite == 0.0f);
	EXPECT(StageFromCore(Body.CoreC) == EColdStage::Normal);
}

// Требование ТЗ: никаких внезапных смертей без предупреждения.
// Перебираем все сочетания погоды, одежды и нагрузки, в том числе в промокшей одежде при -45.
// Проектный предел: от первого признака до падения не меньше двух минут даже в худшем случае.
TEST_CASE(Thermal_NeverKillsWithoutWarning)
{
	const FClothing Outfits[] = { Outfit::Indoor, Outfit::Work, Outfit::Expedition };
	const float Loads[] = { Activity::Rest, Activity::LightWork, Activity::Walk, Activity::HardWork };
	float Shortest = 1.0e9f;
	for (int Weather = 0; Weather < WeatherCount; ++Weather)
	{
		for (const FClothing& Clothing : Outfits)
		{
			for (const float Met : Loads)
			{
				for (const float Wetness : { 0.0f, 1.0f })
				{
					for (const float BaseTemp : { -20.0f, -45.0f })
					{
						FThermalBody Body;
						Body.Wetness = Wetness;
						const FTimeline Time = Simulate(Body, Outdoors(static_cast<EWeather>(Weather), BaseTemp), Clothing, Met, 5400.0f);
						if (Time.ToSevere >= 0.0f)
						{
							EXPECT(Time.ToChilled <= Time.ToMild && Time.ToMild <= Time.ToModerate && Time.ToModerate <= Time.ToSevere);
							Shortest = std::min(Shortest, Time.ToSevere - Time.ToChilled);
						}
					}
				}
			}
		}
	}
	EXPECT_MSG(Shortest >= 120.0f, "shortest time from first warning to collapse: " + std::to_string(Shortest) + " s");
}

// Полярный комплект и движение должны позволять работать снаружи дольше целой миссии
// в плохую погоду, а экстремальная метель обязана загонять в укрытие.
TEST_CASE(Thermal_ExpeditionSuitAllowsAMission)
{
	const FTimeline Walking = Simulate({}, Outdoors(EWeather::StrongWind, -30.0f), Outfit::Expedition, Activity::Walk, 1800.0f);
	EXPECT_MSG(Walking.ToMild < 0.0f, "mild hypothermia after " + std::to_string(Walking.ToMild) + " s");

	const FTimeline Standing = Simulate({}, Outdoors(EWeather::ExtremeBlizzard, -30.0f), Outfit::Expedition, Activity::Rest, 3600.0f);
	EXPECT_MSG(Standing.ToMild > 0.0f, "standing still in an extreme blizzard must be dangerous");
}

TEST_CASE(Thermal_EveryFactorMatters)
{
	const auto CoreAfter = [](FThermalEnvironment Environment, FClothing Clothing, float Met, float Wetness)
	{
		FThermalBody Body;
		Body.Wetness = Wetness;
		for (float Time = 0.0f; Time < 600.0f; Time += Step)
		{
			StepThermal(Body, Environment, Clothing, Met, Step);
		}
		return Body.CoreC;
	};

	FThermalEnvironment Base;
	Base.AirTempC = -30.0f;
	Base.WindMs = 5.0f;
	const float Reference = CoreAfter(Base, Outfit::Work, Activity::LightWork, 0.0f);

	FThermalEnvironment Windier = Base;
	Windier.WindMs = 20.0f;
	EXPECT(CoreAfter(Windier, Outfit::Work, Activity::LightWork, 0.0f) < Reference);

	FThermalEnvironment Colder = Base;
	Colder.AirTempC = -45.0f;
	EXPECT(CoreAfter(Colder, Outfit::Work, Activity::LightWork, 0.0f) < Reference);

	FThermalEnvironment NearStove = Base;
	NearStove.RadiantW = 300.0f;
	EXPECT(CoreAfter(NearStove, Outfit::Work, Activity::LightWork, 0.0f) > Reference);

	EXPECT(CoreAfter(Base, Outfit::Work, Activity::LightWork, 1.0f) < Reference);
	EXPECT(CoreAfter(Base, Outfit::Expedition, Activity::LightWork, 0.0f) > Reference);
	EXPECT(CoreAfter(Base, Outfit::Work, Activity::Rest, 0.0f) < Reference);
}

// Непродуваемый слой решает всё на ветру и не важен в штиль.
TEST_CASE(Thermal_WindproofLayerMattersOnlyInWind)
{
	const auto CoreAfter = [](float Windproof, float WindMs)
	{
		FThermalEnvironment Environment;
		Environment.AirTempC = -30.0f;
		Environment.WindMs = WindMs;
		const FClothing Clothing{ 2.5f, Windproof, 2.0f };
		FThermalBody Body;
		for (float Time = 0.0f; Time < 600.0f; Time += Step)
		{
			StepThermal(Body, Environment, Clothing, Activity::LightWork, Step);
		}
		return Body.CoreC;
	};
	EXPECT_MSG(CoreAfter(0.95f, 20.0f) - CoreAfter(0.0f, 20.0f) > 0.4f,
		std::to_string(CoreAfter(0.95f, 20.0f)) + " windproof, " + std::to_string(CoreAfter(0.0f, 20.0f)) + " knitted");
	EXPECT_NEAR(CoreAfter(0.95f, 0.0f), CoreAfter(0.0f, 0.0f), 0.01f);
}

// Персонаж называет настоящую причину, а не случайную.
TEST_CASE(Thermal_ExplainsTheMainCause)
{
	const auto CauseAfter = [](float AirTempC, float WindMs, FClothing Clothing, float Met, float Wetness)
	{
		FThermalEnvironment Environment;
		Environment.AirTempC = AirTempC;
		Environment.WindMs = WindMs;
		FThermalBody Body;
		FThermalReport Report;
		for (float Time = 0.0f; Time < 120.0f; Time += Step)
		{
			Body.Wetness = Wetness;
			Report = StepThermal(Body, Environment, Clothing, Met, Step);
		}
		return Report.Cause;
	};

	EXPECT(CauseAfter(-25.0f, 1.0f, Outfit::Indoor, Activity::Walk, 0.0f) == EColdCause::ThinClothes);
	EXPECT(CauseAfter(-25.0f, 1.0f, Outfit::Expedition, Activity::Walk, 1.0f) == EColdCause::WetClothes);
	EXPECT(CauseAfter(-30.0f, 1.0f, Outfit::Expedition, Activity::Rest, 0.0f) == EColdCause::Idle);
	const FClothing Leaky{ 4.2f, 0.0f, 4.0f };
	EXPECT(CauseAfter(-25.0f, 25.0f, Leaky, Activity::Walk, 0.0f) == EColdCause::Wind);
	EXPECT(CauseAfter(20.0f, 0.0f, Outfit::Work, Activity::LightWork, 0.0f) == EColdCause::None);
}

TEST_CASE(Thermal_RecoversByTheHeater)
{
	FThermalBody Body;
	Body.CoreC = 34.6f;
	Body.SkinC = 24.0f;
	Body.HandsC = 4.0f;
	FThermalEnvironment Shelter;
	Shelter.AirTempC = 18.0f;
	Shelter.RadiantW = 200.0f;
	float Recovery = -1.0f;
	for (float Time = 0.0f; Time < 1800.0f; Time += Step)
	{
		StepThermal(Body, Shelter, Outfit::Work, Activity::Rest, Step);
		if (StageFromCore(Body.CoreC) == EColdStage::Normal)
		{
			Recovery = Time;
			break;
		}
	}
	EXPECT_MSG(Recovery > 45.0f && Recovery < 420.0f, "recovery takes " + std::to_string(Recovery) + " s");
}

TEST_CASE(Thermal_BareHandsFreezeGlovesHelp)
{
	const auto FrostbiteAfter = [](FClothing Clothing)
	{
		FThermalEnvironment Environment = Outdoors(EWeather::StrongWind, -30.0f);
		FThermalBody Body;
		for (float Time = 0.0f; Time < 600.0f; Time += Step)
		{
			StepThermal(Body, Environment, Clothing, Activity::Walk, Step);
		}
		return Body.Frostbite;
	};
	const FClothing BareHands{ 4.2f, 0.92f, 0.0f };
	EXPECT_MSG(FrostbiteAfter(BareHands) > 0.3f, "bare hands: " + std::to_string(FrostbiteAfter(BareHands)));
	EXPECT_MSG(FrostbiteAfter(Outfit::Expedition) < 0.02f, "mittens: " + std::to_string(FrostbiteAfter(Outfit::Expedition)));
}

// Вспотел на бегу — замёрз на привале: настоящая опасность в полярных походах.
TEST_CASE(Thermal_OverexertionSoaksClothes)
{
	FThermalEnvironment Cold;
	Cold.AirTempC = -12.0f;
	FThermalBody Body;
	for (float Time = 0.0f; Time < 900.0f; Time += Step)
	{
		StepThermal(Body, Cold, Outfit::Expedition, Activity::HardWork, Step);
	}
	EXPECT_MSG(Body.Wetness > 0.2f, "wetness " + std::to_string(Body.Wetness));
	EXPECT(Body.CoreC < 39.0f);
}

// Системы связаны: у голодного нет сил дрожать, и он замерзает быстрее сытого.
TEST_CASE(Thermal_HungryFreezesFaster)
{
	const FThermalEnvironment Environment = Outdoors(EWeather::Blizzard, -30.0f);
	FThermalBody Hungry;
	Hungry.Energy = 0.05f;
	const FTimeline Fed = Simulate({}, Environment, Outfit::Work, Activity::LightWork, 3600.0f);
	const FTimeline Starving = Simulate(Hungry, Environment, Outfit::Work, Activity::LightWork, 3600.0f);
	EXPECT_MSG(Starving.ToModerate > 0.0f && Starving.ToModerate < 0.8f * Fed.ToModerate,
		std::to_string(Starving.ToModerate) + " s hungry, " + std::to_string(Fed.ToModerate) + " s fed");
}

// Подвисание сервера не должно ни убивать, ни лечить.
TEST_CASE(Thermal_LongStepMatchesShortSteps)
{
	const FThermalEnvironment Environment = Outdoors(EWeather::Blizzard, -30.0f);
	FThermalBody Smooth;
	FThermalBody Hitched;
	for (int Index = 0; Index < 480; ++Index)
	{
		StepThermal(Smooth, Environment, Outfit::Work, Activity::LightWork, 0.25f);
	}
	for (int Index = 0; Index < 6; ++Index)
	{
		StepThermal(Hitched, Environment, Outfit::Work, Activity::LightWork, 20.0f);
	}
	EXPECT_NEAR(Smooth.CoreC, Hitched.CoreC, 0.05f);
	EXPECT_NEAR(Smooth.HandsC, Hitched.HandsC, 0.3f);
}

TEST_CASE(Room_WarmsUpAndOpenDoorMatters)
{
	FRoomConditions Closed;
	Closed.WindMs = 16.0f;
	Closed.HeaterW = 6000.0f;
	FRoomConditions Open = Closed;
	Open.OpenDoorAreaM2 = 1.8f;

	FRoom Room;
	Room.TempC = -12.0f;
	EXPECT_NEAR(Room.Equilibrium(Closed), 20.0f, 0.01f);
	EXPECT_MSG(Room.Equilibrium(Open) < -15.0f, "open door: " + std::to_string(Room.Equilibrium(Open)));

	float Minutes = 0.0f;
	while (Room.TempC < 15.0f && Minutes < 60.0f)
	{
		Room.Step(Closed, 15.0f, DefaultThermalTimeScale);
		Minutes += 0.25f;
	}
	EXPECT_MSG(Minutes >= 1.5f && Minutes <= 6.0f, "warm-up takes " + std::to_string(Minutes) + " min");
}

TEST_CASE(Room_ThermostatStopsHeatingButNeverCools)
{
	FRoomConditions Conditions;
	Conditions.HeaterW = 6000.0f;
	FRoom Room;
	Room.TempC = 19.0f;
	for (int Index = 0; Index < 1000; ++Index)
	{
		Room.Step(Conditions, 1.0f, DefaultThermalTimeScale);
		EXPECT(Room.TempC <= 20.001f);
	}
	EXPECT_NEAR(Room.TempC, 20.0f, 0.01f);

	Room.TempC = 26.0f; // натопили печью выше уставки
	Room.Step(Conditions, 1.0f, DefaultThermalTimeScale);
	EXPECT(Room.TempC > 25.0f && Room.TempC < 26.0f);
}

TEST_CASE(Room_StepSizeDoesNotMatter)
{
	FRoomConditions Conditions;
	Conditions.WindMs = 10.0f;
	Conditions.HeaterW = 2000.0f;
	FRoom Fine;
	FRoom Coarse;
	for (int Index = 0; Index < 1200; ++Index)
	{
		Fine.Step(Conditions, 0.25f, 10.0f);
	}
	Coarse.Step(Conditions, 300.0f, 10.0f);
	EXPECT_NEAR(Fine.TempC, Coarse.TempC, 0.05f);
}
