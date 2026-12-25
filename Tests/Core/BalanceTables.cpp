// Печатает таблицы баланса в Markdown. Они вставлены в Documentation/MISSION_DESIGN.md:
// при изменении модели таблицы нужно пересчитать этой программой, а не править руками.

#include "WhiteoutCore/Room.h"
#include "WhiteoutCore/SnowTracks.h"
#include "WhiteoutCore/Thermal.h"
#include "WhiteoutCore/Weather.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string>

using namespace Whiteout;

namespace
{
	const char* const WeatherNames[WeatherCount] = {
		"Спокойный мороз", "Лёгкий снегопад", "Умеренный ветер", "Сильный ветер",
		"Снежная буря", "Экстремальная метель", "Временное прояснение"
	};

	constexpr float BaseTempC = -30.0f;
	constexpr float Limit = 3600.0f;

	std::string Clock(float Seconds)
	{
		if (Seconds < 0.0f)
		{
			return "не наступает";
		}
		char Text[32];
		const int Whole = static_cast<int>(std::lround(Seconds));
		std::snprintf(Text, sizeof(Text), "%d:%02d", Whole / 60, Whole % 60);
		return Text;
	}

	/** Время до указанной стадии или -1, если за час она не наступила. */
	float TimeTo(EColdStage Wanted, EWeather Kind, const FClothing& Clothing, float Met)
	{
		const FWeatherProfile& Profile = GetWeatherProfile(Kind);
		FThermalEnvironment Environment;
		Environment.AirTempC = BaseTempC + Profile.TempOffsetC;
		Environment.WindMs = Profile.WindMs;
		Environment.Snowfall = std::max(Profile.Snowfall, Profile.Drift);
		FThermalBody Body;
		for (float Time = 0.0f; Time < Limit; Time += 0.25f)
		{
			if (StepThermal(Body, Environment, Clothing, Met, 0.25f).Stage >= Wanted)
			{
				return Time;
			}
		}
		return -1.0f;
	}

	void PrintWeather()
	{
		std::printf("### Погода\n\n| Погода | Ветер, м/с | Порывы до | Видимость, м | Воздух, °C | Ощущается, °C | След глубиной 12 см живёт |\n|---|---:|---:|---:|---:|---:|---:|\n");
		for (int Index = 0; Index < WeatherCount; ++Index)
		{
			const FWeatherProfile& Profile = GetWeatherProfile(static_cast<EWeather>(Index));
			const float Air = BaseTempC + Profile.TempOffsetC;
			const float Lifetime = FSnowTracks::LifetimeSeconds(12.0f, Profile.Snowfall, Profile.Drift);
			std::printf("| %s | %.1f | %.0f | %.0f | %.0f | %.0f | %s |\n", WeatherNames[Index],
				static_cast<double>(Profile.WindMs), static_cast<double>(Profile.WindMs * (1.0f + Profile.GustFraction)),
				static_cast<double>(Profile.VisibilityM), static_cast<double>(Air), static_cast<double>(WindChillC(Air, Profile.WindMs)),
				std::isinf(Lifetime) ? "не заносится" : Clock(Lifetime).c_str());
		}
	}

	void PrintSurvival(const char* Title, const FClothing& Clothing)
	{
		std::printf("\n### %s\n\n| Погода | Стоит: замёрз | Стоит: упал | Идёт: замёрз | Идёт: упал |\n|---|---:|---:|---:|---:|\n", Title);
		for (int Index = 0; Index < WeatherCount; ++Index)
		{
			const EWeather Kind = static_cast<EWeather>(Index);
			std::printf("| %s | %s | %s | %s | %s |\n", WeatherNames[Index],
				Clock(TimeTo(EColdStage::Chilled, Kind, Clothing, Activity::Rest)).c_str(),
				Clock(TimeTo(EColdStage::Severe, Kind, Clothing, Activity::Rest)).c_str(),
				Clock(TimeTo(EColdStage::Chilled, Kind, Clothing, Activity::Walk)).c_str(),
				Clock(TimeTo(EColdStage::Severe, Kind, Clothing, Activity::Walk)).c_str());
		}
	}

	/** Время до указанной степени обморожения кистей на ходу или -1. */
	float TimeToFrostbite(float Wanted, EWeather Kind, float GloveClo)
	{
		const FWeatherProfile& Profile = GetWeatherProfile(Kind);
		FThermalEnvironment Environment;
		Environment.AirTempC = BaseTempC + Profile.TempOffsetC;
		Environment.WindMs = Profile.WindMs;
		FClothing Clothing = Outfit::Expedition;
		Clothing.GloveClo = GloveClo;
		FThermalBody Body;
		for (float Time = 0.0f; Time < Limit; Time += 0.25f)
		{
			StepThermal(Body, Environment, Clothing, Activity::Walk, 0.25f);
			if (Body.Frostbite >= Wanted)
			{
				return Time;
			}
		}
		return -1.0f;
	}

	void PrintHands()
	{
		std::printf("\n### Обморожение кистей на ходу (полярный комплект, меняются только перчатки)\n\n| Погода | Голые руки: 10 %% | Голые руки: 50 %% | Тонкие перчатки: 10 %% | Рукавицы: 10 %% |\n|---|---:|---:|---:|---:|\n");
		for (const EWeather Kind : { EWeather::CalmFrost, EWeather::ModerateWind, EWeather::StrongWind, EWeather::ExtremeBlizzard })
		{
			std::printf("| %s | %s | %s | %s | %s |\n", WeatherNames[static_cast<int>(Kind)],
				Clock(TimeToFrostbite(0.1f, Kind, 0.0f)).c_str(), Clock(TimeToFrostbite(0.5f, Kind, 0.0f)).c_str(),
				Clock(TimeToFrostbite(0.1f, Kind, 1.0f)).c_str(), Clock(TimeToFrostbite(0.1f, Kind, 4.0f)).c_str());
		}
	}

	void PrintRoom()
	{
		std::printf("\n### Помещение 60 м³ при -30 °C снаружи и ветре 16 м/с\n\n| Отопление | Дверь закрыта, °C | Дверь открыта, °C |\n|---|---:|---:|\n");
		const FRoom Room;
		for (const float Heater : { 0.0f, 2000.0f, 6000.0f })
		{
			FRoomConditions Conditions;
			Conditions.OutsideC = BaseTempC;
			Conditions.WindMs = 16.0f;
			Conditions.HeaterW = Heater;
			const float Closed = Room.Equilibrium(Conditions);
			Conditions.OpenDoorAreaM2 = 1.8f;
			std::printf("| %.0f кВт | %.0f | %.0f |\n", static_cast<double>(Heater) / 1000.0,
				static_cast<double>(Closed), static_cast<double>(Room.Equilibrium(Conditions)));
		}
	}
}

int main()
{
	std::printf("Базовая температура %.0f °C, ускорение тепловых процессов x%.0f. Время — минуты:секунды.\n\n",
		static_cast<double>(BaseTempC), static_cast<double>(DefaultThermalTimeScale));
	PrintWeather();
	PrintSurvival("Домашняя одежда (1 clo, без перчаток)", Outfit::Indoor);
	PrintSurvival("Рабочая куртка (2,2 clo, тонкие перчатки)", Outfit::Work);
	PrintSurvival("Полярный комплект (4,2 clo, рукавицы)", Outfit::Expedition);
	PrintHands();
	PrintRoom();
	return 0;
}
