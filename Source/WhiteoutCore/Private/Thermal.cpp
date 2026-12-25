#include "WhiteoutCore/Thermal.h"

#include <algorithm>
#include <cmath>

namespace Whiteout
{
	namespace
	{
		constexpr float BodyAreaM2 = 1.9f;
		constexpr float CoreCapacityJ = 0.9f * 80.0f * 3490.0f; // 80 кг, 3490 Дж/(кг·К)
		constexpr float SkinCapacityJ = 0.1f * 80.0f * 3490.0f;
		constexpr float WattsPerMet = 58.2f * BodyAreaM2;
		constexpr float CloToSI = 0.155f;   // м²·К/Вт на 1 clo
		constexpr float RadiativeH = 4.5f;  // теплообмен излучением, Вт/(м²·К)
		constexpr float MaxStepSeconds = 5.0f;
		constexpr float MaxShiverWM2 = 115.0f;   // дольше нескольких минут сильнее дрожать нельзя
		constexpr float EnergyReserveJ = 1.0e7f; // примерно 2400 ккал

		constexpr float ChilledCoreC = 36.4f;
		constexpr float MildCoreC = 35.5f;
		constexpr float ModerateCoreC = 34.0f;
		constexpr float SevereCoreC = 32.0f;

		constexpr float FreezingTissueC = -0.55f;
		constexpr float HandsTimeConstant = 420.0f;

		float Saturate(float Value)
		{
			return std::clamp(Value, 0.0f, 1.0f);
		}

		/** Доля пути от From к To. */
		float Ramp(float From, float To, float Value)
		{
			return Saturate((Value - From) / (To - From));
		}

		float ConvectiveH(float WindMs)
		{
			return std::max(3.1f, 8.3f * std::pow(std::max(WindMs, 0.0f), 0.6f));
		}

		/**
		 * Доля изоляции, которая остаётся на ветру. Приближение поправки ISO 11079:
		 * даже непродуваемая одежда теряет в бурю больше половины, вязаная — почти всё.
		 */
		float InsulationLeftInWind(float Windproof, float WindMs)
		{
			const float Floor = 0.15f + 0.27f * Saturate(Windproof);
			return Floor + (1.0f - Floor) * std::exp(-0.15f * std::max(WindMs, 0.0f));
		}

		/** Сопротивление теплопередаче от кожи к воздуху, м²·К/Вт. */
		float TotalResistance(float Clo, float Windproof, float Wetness, float WindMs)
		{
			const float WetLoss = 1.0f - 0.65f * Saturate(Wetness);
			const float Fabric = CloToSI * std::max(Clo, 0.0f) * WetLoss * InsulationLeftInWind(Windproof, WindMs);
			const float AirLayer = 1.0f / (ConvectiveH(WindMs) + RadiativeH);
			return Fabric + AirLayer;
		}

		float DryLossW(float SkinC, float AirC, float Resistance)
		{
			return BodyAreaM2 * (SkinC - AirC) / Resistance;
		}

		/** Проводимость ядро -> кожа: сосуды сужаются на холоде и расширяются в жару. */
		float CoreSkinConductance(const FThermalBody& Body)
		{
			const float WarmSignal = std::max(0.0f, Body.CoreC - 36.8f);
			const float ColdSignal = std::max(0.0f, 33.7f - Body.SkinC);
			const float BloodFlow = std::clamp((6.3f + 50.0f * WarmSignal) / (1.0f + 0.5f * ColdSignal), 0.5f, 90.0f);
			return 5.28f + 1.163f * BloodFlow;
		}

		/** Дрожь, Вт/м², которую тело хотело бы развить. Пропадает при глубоком переохлаждении. */
		float WantedShiver(const FThermalBody& Body)
		{
			const float ColdSkin = std::max(0.0f, 33.7f - Body.SkinC);
			const float ColdCore = std::max(0.0f, 36.8f - Body.CoreC);
			return std::min(19.4f * ColdSkin * ColdCore, MaxShiverWM2) * Ramp(31.0f, 33.0f, Body.CoreC);
		}

		/** Дрожь, на которую хватает сил. */
		float ActualShiver(const FThermalBody& Body)
		{
			return WantedShiver(Body) * Ramp(0.0f, 0.35f, Body.Energy);
		}

		/** Сравнивает потери с вариантами «если бы не…» и находит, что вредит сильнее всего. */
		EColdCause FindCause(const FThermalBody& Body, const FThermalEnvironment& Env, const FClothing& Clothing, float ActivityMet, float LossW)
		{
			const float NoWind = DryLossW(Body.SkinC, Env.AirTempC, TotalResistance(Clothing.Clo, Clothing.Windproof, Body.Wetness, 0.0f));
			const float Dry = DryLossW(Body.SkinC, Env.AirTempC, TotalResistance(Clothing.Clo, Clothing.Windproof, 0.0f, Env.WindMs));
			const float Warm = DryLossW(Body.SkinC, Env.AirTempC,
				TotalResistance(std::max(Clothing.Clo, Outfit::Expedition.Clo), std::max(Clothing.Windproof, Outfit::Expedition.Windproof), Body.Wetness, Env.WindMs));

			struct FCandidate
			{
				EColdCause Cause;
				float Watts;
			};
			const FCandidate Candidates[] = {
				{ EColdCause::Wind, LossW - NoWind },
				{ EColdCause::WetClothes, LossW - Dry },
				{ EColdCause::ThinClothes, LossW - Warm },
				{ EColdCause::Idle, std::max(0.0f, Activity::Walk - ActivityMet) * WattsPerMet },
				{ EColdCause::Exhausted, (WantedShiver(Body) - ActualShiver(Body)) * BodyAreaM2 },
			};

			FCandidate Best{ EColdCause::AirTemperature, 0.15f * LossW };
			for (const FCandidate& Candidate : Candidates)
			{
				if (Candidate.Watts > Best.Watts)
				{
					Best = Candidate;
				}
			}
			return Best.Cause;
		}
	}

	EColdStage StageFromCore(float CoreC)
	{
		if (CoreC > ChilledCoreC) { return EColdStage::Normal; }
		if (CoreC > MildCoreC) { return EColdStage::Chilled; }
		if (CoreC > ModerateCoreC) { return EColdStage::Mild; }
		if (CoreC > SevereCoreC) { return EColdStage::Moderate; }
		return EColdStage::Severe;
	}

	FThermalReport StepThermal(FThermalBody& Body, const FThermalEnvironment& Env, const FClothing& Clothing, float ActivityMet, float DeltaSeconds, float TimeScale)
	{
		const float Met = std::clamp(ActivityMet, 0.8f, 8.0f);
		const float MetabolicW = Met * WattsPerMet;
		// Вдох ледяного воздуха забирает тепло тем сильнее, чем тяжелее дыхание.
		const float BreathLossW = MetabolicW * (0.0014f * std::max(0.0f, 34.0f - Env.AirTempC) + 0.05f);

		float Remaining = std::max(DeltaSeconds, 0.0f) * std::max(TimeScale, 0.0f);
		float LossW = 0.0f;
		float NetW = 0.0f;

		do
		{
			const float Step = std::min(Remaining, MaxStepSeconds);
			Remaining -= Step;

			// Разогревшись, человек расстёгивается; если не помогает — потеет.
			const float Venting = 1.0f - 0.5f * Ramp(37.0f, 37.4f, Body.CoreC);
			const float Resistance = TotalResistance(Clothing.Clo * Venting, Clothing.Windproof, Body.Wetness, Env.WindMs);
			LossW = DryLossW(Body.SkinC, Env.AirTempC, Resistance);

			const float Sweating = Ramp(37.2f, 38.2f, Body.CoreC);
			const float SweatW = 600.0f * Sweating;
			const float ShiverW = ActualShiver(Body) * BodyAreaM2;
			const float CoreToSkinW = CoreSkinConductance(Body) * BodyAreaM2 * (Body.CoreC - Body.SkinC);

			const float CoreW = MetabolicW + ShiverW - BreathLossW - CoreToSkinW;
			const float SkinW = CoreToSkinW + Env.RadiantW - LossW - SweatW;
			NetW = CoreW + SkinW;

			Body.CoreC = std::clamp(Body.CoreC + CoreW * Step / CoreCapacityJ, 20.0f, 39.5f);
			Body.SkinC = std::clamp(Body.SkinC + SkinW * Step / SkinCapacityJ, std::min(Env.AirTempC, 10.0f), 38.5f);

			Body.Energy = Saturate(Body.Energy - (MetabolicW + ShiverW) * Step / EnergyReserveJ);

			// Одежда намокает от пота и от снега, тающего на тёплой ткани; сохнет в тепле.
			const float Soaking = Sweating / 900.0f + Env.Snowfall * (1.0f - 0.8f * Clothing.Windproof) / 5400.0f;
			const float Drying = (Ramp(0.0f, 25.0f, Env.AirTempC) + Ramp(0.0f, 400.0f, Env.RadiantW)) / 3600.0f;
			Body.Wetness = Saturate(Body.Wetness + (Soaking - Drying) * Step);

			// Кисти: приток крови падает вместе с температурой кожи и ядра, движение его поддерживает.
			const float CoreSupply = Ramp(34.5f, 36.6f, Body.CoreC);
			const float BloodH = 2.5f + CoreSupply * (14.0f * Ramp(27.0f, 34.0f, Body.SkinC) + 3.5f * Ramp(1.0f, 4.0f, Met));
			const float AirH = 1.0f / TotalResistance(Clothing.GloveClo, Clothing.Windproof, Body.Wetness, Env.WindMs);
			const float HandsTarget = (BloodH * Body.CoreC + AirH * Env.AirTempC + 0.04f * Env.RadiantW) / (BloodH + AirH);
			Body.HandsC += (HandsTarget - Body.HandsC) * (1.0f - std::exp(-Step / HandsTimeConstant));

			const float Freezing = std::max(0.0f, FreezingTissueC - Body.HandsC);
			const float Thawing = Ramp(15.0f, 30.0f, Body.HandsC);
			Body.Frostbite = Saturate(Body.Frostbite + (Freezing / 90000.0f - Thawing / 28800.0f) * Step);
		}
		while (Remaining > 0.0f);

		FThermalReport Report;
		Report.Stage = StageFromCore(Body.CoreC);
		Report.NetHeatW = NetW;
		Report.Shiver = ActualShiver(Body) / MaxShiverWM2;
		Report.SpeedFactor = 0.45f + 0.55f * Ramp(32.0f, 35.5f, Body.CoreC);
		Report.HandFactor = (0.35f + 0.65f * Ramp(2.0f, 20.0f, Body.HandsC)) * (1.0f - 0.4f * Body.Frostbite);
		if (NetW < 0.0f && Body.SkinC < 33.0f)
		{
			Report.Cause = FindCause(Body, Env, Clothing, Met, LossW);
		}
		return Report;
	}
}
